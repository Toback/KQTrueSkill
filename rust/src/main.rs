//! Rust port of KQTrueSkill/KQTrueSkill.py.
//!
//! Reads the canonical datasets, runs TrueSkill over every match in
//! chronological order, and writes PlayerSkill.csv plus one HTML page per
//! player into docs/. Output is byte-identical to the Python version.
//!
//! Usage: kqtrueskill [REPO_ROOT]   (defaults to the parent of this crate)

mod pyfmt;
mod trueskill;

use pyfmt::{csv_field, fixed, json_str, parse_csv, repr, repr_s};
use std::collections::HashMap;
use std::fmt::Write as _;
use std::path::{Path, PathBuf};
use std::time::Instant;
use trueskill::{Rater, G};

const DATASETS: &[(&str, &str)] = &[
    ("datasets/2019 Players.csv", "datasets/2019 game results.csv"),
    ("datasets/SF-PDX-SEA-LA Players.csv", "datasets/SF-PDX-SEA-LA game results.csv"),
    ("datasets/BB Players.csv", "datasets/BB game results.csv"),
    ("datasets/CC Players.csv", "datasets/CC game results.csv"),
    ("datasets/Midwest players.csv", "datasets/Midwest game results.csv"),
    ("datasets/Coronation players.csv", "datasets/Coronation game results.csv"),
];

type Pid = usize;
type Tid = usize;

struct Player {
    name: String,
    scene: String,
    /// playerteams[player][tournament] (last assignment wins, as in Python)
    teams: HashMap<Tid, String>,
    /// playertournaments[player], one entry per roster appearance
    tournaments: Vec<Tid>,
    games: i64,
    wins: i64,
    losses: i64,
}

struct Tournament {
    name: String,
    teams: Vec<Vec<Pid>>,
    team_idx: HashMap<String, usize>,
    /// (year, month, day) of the first match seen in file order
    date: Option<(i32, u32, u32)>,
}

struct Match {
    tid: Tid,
    team1: usize,
    team2: usize,
    w1: i64,
    w2: i64,
    utc: i64,
}

#[derive(Clone)]
struct Agg {
    wins: i64,
    losses: i64,
    net: f64,
    /// offset into AggTable::bits of this entry's tournament set
    bits: u32,
}

/// Insertion-ordered map other_player -> Agg (mirrors a Python dict),
/// one per player. Each entry's tournament set is a bitset indexed by date
/// rank, so iterating it yields tournaments already in date order.
struct AggTable {
    words: usize,
    order: Vec<Vec<(Pid, Agg)>>,
    bits: Vec<u64>,
}

impl AggTable {
    /// Date ranks of the tournaments in an entry, ascending.
    fn ranks(&self, a: &Agg) -> impl Iterator<Item = usize> + '_ {
        let ws = &self.bits[a.bits as usize..a.bits as usize + self.words];
        ws.iter().enumerate().flat_map(|(w, &word)| {
            let mut word = word;
            std::iter::from_fn(move || {
                if word == 0 {
                    return None;
                }
                let b = word.trailing_zeros() as usize;
                word &= word - 1;
                Some(w * 64 + b)
            })
        })
    }
}

#[derive(Default)]
struct History {
    players: Vec<Player>,
    player_idx: HashMap<String, Pid>,
    tournaments: Vec<Tournament>,
    tournament_idx: HashMap<String, Tid>,
    matches: Vec<Match>,
    incomplete_players: Vec<String>,
    ratings: Vec<G>,
    /// snapshots[tid]: everyone's rating after that tournament's last match
    /// (empty if the tournament had no matches).
    snapshots: Vec<Vec<G>>,
    /// date_rank[tid]: position of the tournament in date order
    date_rank: Vec<u32>,
    by_rank: Vec<Tid>,
    /// mu change of every rostered player in every match, in match order
    dmu: Vec<f64>,
    by_teammate: Option<AggTable>,
    by_opponent: Option<AggTable>,
}

/// Write `data` unless the file already holds exactly that. Returns whether
/// it wrote. Truncate+rewrite is far slower than reading from page cache.
fn write_if_changed(path: &Path, data: &[u8]) -> bool {
    if std::fs::read(path).ok().as_deref() == Some(data) {
        return false;
    }
    std::fs::write(path, data).unwrap_or_else(|e| panic!("{path:?}: {e}"));
    true
}

fn push_int(out: &mut String, v: i64) {
    if v < 0 {
        out.push('-');
    }
    out.push_str(pyfmt::itoa_buf(v.unsigned_abs()).as_str());
}

/// Parse "%Y-%m-%dT%H:%M:%S%z" -> (utc seconds, local date).
fn parse_time(s: &str) -> (i64, (i32, u32, u32)) {
    let b = s.as_bytes();
    let num = |a: usize, e: usize| -> i64 { s[a..e].parse().unwrap_or_else(|_| panic!("bad time {s:?}")) };
    assert!(b.len() >= 20 && b[4] == b'-' && b[7] == b'-' && b[10] == b'T', "bad time {s:?}");
    let (y, mo, d) = (num(0, 4), num(5, 7), num(8, 10));
    let (h, mi, se) = (num(11, 13), num(14, 16), num(17, 19));
    let tz = &s[19..];
    let off = if tz == "Z" {
        0
    } else {
        let sign = match &tz[..1] {
            "+" => 1,
            "-" => -1,
            _ => panic!("bad tz {s:?}"),
        };
        let digits: String = tz[1..].chars().filter(|c| *c != ':').collect();
        let hh: i64 = digits[0..2].parse().unwrap();
        let mm: i64 = digits[2..4].parse().unwrap();
        sign * (hh * 3600 + mm * 60)
    };
    // days from civil (Howard Hinnant)
    let (yy, m) = if mo <= 2 { (y - 1, mo + 9) } else { (y, mo - 3) };
    let era = yy.div_euclid(400);
    let yoe = yy - era * 400;
    let doy = (153 * m + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    let days = era * 146097 + doe - 719468;
    let local = days * 86400 + h * 3600 + mi * 60 + se;
    (local - off, (y as i32, mo as u32, d as u32))
}

impl History {
    fn tid(&mut self, name: &str) -> Tid {
        if let Some(&t) = self.tournament_idx.get(name) {
            return t;
        }
        self.tournaments.push(Tournament {
            name: name.to_string(),
            teams: Vec::new(),
            team_idx: HashMap::new(),
            date: None,
        });
        let t = self.tournaments.len() - 1;
        self.tournament_idx.insert(name.to_string(), t);
        t
    }

    fn add_player(&mut self, playername: &str, scene: &str, team: &str, tournament: &str) {
        let t = self.tid(tournament);
        if team.trim().is_empty() {
            panic!("{tournament}.add_player: empty team");
        }
        let tour = &mut self.tournaments[t];
        let (team_i, name, scene) = match tour.team_idx.get(team) {
            Some(&ti) => {
                if playername.is_empty() {
                    let n = format!("{team} {}", tour.teams[ti].len() + 1);
                    self.incomplete_players.push(format!("{tournament}: {n}"));
                    (ti, n, String::new())
                } else {
                    (ti, playername.to_string(), scene.to_string())
                }
            }
            None => {
                tour.teams.push(Vec::new());
                let ti = tour.teams.len() - 1;
                tour.team_idx.insert(team.to_string(), ti);
                if playername.is_empty() {
                    let n = format!("{team} 1");
                    self.incomplete_players.push(format!("{tournament}: {n}"));
                    (ti, n, String::new())
                } else {
                    (ti, playername.to_string(), scene.to_string())
                }
            }
        };
        let pid = match self.player_idx.get(&name) {
            Some(&p) => p,
            None => {
                self.players.push(Player {
                    name: name.clone(),
                    scene: String::new(),
                    teams: HashMap::new(),
                    tournaments: Vec::new(),
                    games: 0,
                    wins: 0,
                    losses: 0,
                });
                self.player_idx.insert(name, self.players.len() - 1);
                self.players.len() - 1
            }
        };
        self.tournaments[t].teams[team_i].push(pid);
        let p = &mut self.players[pid];
        p.scene = scene;
        p.teams.insert(t, team.to_string());
        p.tournaments.push(t);
    }

    fn ingest_players(&mut self, path: &Path) {
        let text = std::fs::read_to_string(path).unwrap_or_else(|e| panic!("{path:?}: {e}"));
        let mut last_team = String::new();
        // NB: like the Python, the first row is always skipped as a header.
        for row in parse_csv(&text).into_iter().skip(1) {
            let mut team = row[1].clone();
            if team.trim().is_empty() {
                team = last_team.clone();
            } else {
                last_team = team.clone();
            }
            self.add_player(&row[2], &row[3], &team, &row[0]);
        }
    }

    fn ingest_matches(&mut self, path: &Path) {
        let text = std::fs::read_to_string(path).unwrap_or_else(|e| panic!("{path:?}: {e}"));
        let mut errors = String::new();
        // NB: like the Python, the first row is always skipped as a header,
        // even in files that don't have one.
        for row in parse_csv(&text).into_iter().skip(1) {
            let Some(&tid) = self.tournament_idx.get(&row[0]) else {
                panic!("{} not found in tournaments", row[0]);
            };
            let tour = &mut self.tournaments[tid];
            let t1 = tour.team_idx.get(&row[2]).copied();
            let t2 = tour.team_idx.get(&row[3]).copied();
            if t1.is_none() {
                let _ = writeln!(errors, "{} not found in teams[{}]. team 2 was {}.", row[2], row[0], row[3]);
            }
            if t2.is_none() {
                let _ = writeln!(errors, "{} not found in teams[{}]. team 1 was {}.", row[3], row[0], row[2]);
            }
            let (utc, date) = parse_time(&row[6]);
            if tour.date.is_none() {
                tour.date = Some(date);
            }
            if let (Some(team1), Some(team2)) = (t1, t2) {
                self.matches.push(Match {
                    tid,
                    team1,
                    team2,
                    w1: row[4].trim().parse().unwrap(),
                    w2: row[5].trim().parse().unwrap(),
                    utc,
                });
            }
        }
        if !errors.is_empty() {
            panic!("{errors}");
        }
    }

    fn calculate(&mut self) {
        // Python re-sorts (stably) after every dataset; one stable sort of the
        // concatenation is equivalent.
        self.matches.sort_by_key(|m| m.utc);
        let np = self.players.len();
        self.ratings = vec![G::default_rating(); np];
        let bot = G::new(5.0, 2.0);
        let dbg = std::env::var_os("KQ_DUMP_RATES").is_some();
        self.snapshots = vec![Vec::new(); self.tournaments.len()];
        let all: Vec<Tid> = (0..self.tournaments.len()).collect();
        self.date_rank = vec![0; all.len()];
        self.by_rank = self.sort_by_date(&all);
        for (i, &t) in self.by_rank.iter().enumerate() {
            self.date_rank[t] = i as u32;
        }
        let mut rater = Rater::default();
        let mut current: Option<Tid> = None;
        let mut r1: Vec<G> = Vec::new();
        let mut r2: Vec<G> = Vec::new();
        let matches = std::mem::take(&mut self.matches);
        for m in &matches {
            if current != Some(m.tid) {
                if let Some(c) = current {
                    self.snapshots[c].clone_from(&self.ratings);
                }
                current = Some(m.tid);
            }
            let tour = &self.tournaments[m.tid];
            let team1 = &tour.teams[m.team1];
            let team2 = &tour.teams[m.team2];
            for &p in team1 {
                let pl = &mut self.players[p];
                pl.games += m.w1 + m.w2;
                pl.wins += m.w1;
                pl.losses += m.w2;
            }
            for &p in team2 {
                let pl = &mut self.players[p];
                pl.games += m.w1 + m.w2;
                pl.wins += m.w2;
                pl.losses += m.w1;
            }
            r1.clear();
            r1.extend(team1.iter().map(|&p| self.ratings[p]));
            r2.clear();
            r2.extend(team2.iter().map(|&p| self.ratings[p]));
            // teams with < 5 players are padded with low-skill bots
            while r1.len() < 5 {
                r1.push(bot);
            }
            while r2.len() < 5 {
                r2.push(bot);
            }
            for _ in 0..m.w1 {
                rater.rate_win(&mut r1, &mut r2);
                if dbg { println!("RATE {}", r1.iter().chain(r2.iter()).map(|g| format!("{}/{}", repr_s(g.pi), repr_s(g.tau))).collect::<Vec<_>>().join(" ")); }
            }
            for _ in 0..m.w2 {
                rater.rate_win(&mut r2, &mut r1);
                if dbg { println!("RATE {}", r1.iter().chain(r2.iter()).map(|g| format!("{}/{}", repr_s(g.pi), repr_s(g.tau))).collect::<Vec<_>>().join(" ")); }
            }
            // per-player mu change, team1 then team2, for the observers
            for (team, new) in [(team1, &r1), (team2, &r2)] {
                for (i, &p) in team.iter().enumerate() {
                    self.dmu.push(new[i].mu() - self.ratings[p].mu());
                }
            }
            for (i, &p) in team1.iter().enumerate() {
                self.ratings[p] = r1[i];
            }
            for (i, &p) in team2.iter().enumerate() {
                self.ratings[p] = r2[i];
            }
        }
        self.matches = matches;
        if let Some(c) = current {
            self.snapshots[c].clone_from(&self.ratings);
        }
    }

    /// RatingsChangeByTeammate / RatingsChangeByOpponent: replay the
    /// per-match rating changes into per-player aggregate tables.
    ///
    /// Works one player at a time (in that player's match order, which gives
    /// the same insertion order as the Python dicts) so the "other player ->
    /// row" lookup is a small reusable array instead of an np x np index.
    fn aggregate(&self, opponents: bool) -> AggTable {
        let np = self.players.len();
        // appearances[me] = (match index, index into dmu, side) in match order
        let mut appearances: Vec<Vec<(u32, u32, bool)>> = vec![Vec::new(); np];
        let mut k = 0u32;
        for (mi, m) in self.matches.iter().enumerate() {
            let tour = &self.tournaments[m.tid];
            for (side, team) in [(false, m.team1), (true, m.team2)] {
                for &me in &tour.teams[team] {
                    appearances[me].push((mi as u32, k, side));
                    k += 1;
                }
            }
        }
        let words = self.tournaments.len().div_ceil(64).max(1);
        let mut bits: Vec<u64> = Vec::new();
        let mut order: Vec<Vec<(Pid, Agg)>> = Vec::with_capacity(np);
        let mut stamp = vec![usize::MAX; np];
        let mut slot = vec![0u32; np];
        #[allow(clippy::needless_range_loop)]
        for me in 0..np {
            let mut row: Vec<(Pid, Agg)> = Vec::new();
            for &(mi, k, side) in &appearances[me] {
                let m = &self.matches[mi as usize];
                let tour = &self.tournaments[m.tid];
                let (mine, theirs, w, l) = if side {
                    (&tour.teams[m.team2], &tour.teams[m.team1], m.w2, m.w1)
                } else {
                    (&tour.teams[m.team1], &tour.teams[m.team2], m.w1, m.w2)
                };
                let dmu = self.dmu[k as usize];
                let rank = self.date_rank[m.tid] as usize;
                let others = if opponents { theirs } else { mine };
                for &o in others {
                    if !opponents && o == me {
                        continue;
                    }
                    if stamp[o] != me {
                        stamp[o] = me;
                        slot[o] = row.len() as u32;
                        row.push((o, Agg { wins: 0, losses: 0, net: 0.0, bits: bits.len() as u32 }));
                        bits.resize(bits.len() + words, 0);
                    }
                    let a = &mut row[slot[o] as usize].1;
                    a.wins += w;
                    a.losses += l;
                    a.net += dmu;
                    bits[a.bits as usize + rank / 64] |= 1u64 << (rank % 64);
                }
            }
            order.push(row);
        }
        AggTable { words, order, bits }
    }

    fn date(&self, t: Tid) -> (i32, u32, u32) {
        self.tournaments[t]
            .date
            .unwrap_or_else(|| panic!("no matches/date for tournament {}", self.tournaments[t].name))
    }

    fn sort_by_date(&self, ts: &[Tid]) -> Vec<Tid> {
        let mut v = ts.to_vec();
        v.sort_by_key(|&t| self.date(t));
        v
    }

    fn sorted_players(&self) -> Vec<Pid> {
        let mut v: Vec<Pid> = (0..self.players.len()).collect();
        v.sort_by(|&a, &b| self.players[a].name.cmp(&self.players[b].name));
        v
    }

    fn write_player_ratings(&self, path: &Path) {
        let all: Vec<Tid> = (0..self.tournaments.len()).collect();
        let tl = self.sort_by_date(&all);
        let mut out = String::with_capacity(1 << 20);
        out.push_str("Player Name,scene,trueskill,tourneys,games,wins,losses,win%");
        for _ in 0..2 {
            for &t in &tl {
                out.push(',');
                csv_field(&mut out, &self.tournaments[t].name);
            }
        }
        out.push_str("\r\n");
        for p in self.sorted_players() {
            let pl = &self.players[p];
            let r = self.ratings[p];
            if pl.games == 0 {
                panic!("{}: division by zero; probably a player with zero games", pl.name);
            }
            csv_field(&mut out, &pl.name);
            out.push(',');
            csv_field(&mut out, &pl.scene);
            out.push(',');
            repr(&mut out, r.mu() - 3.0 * r.sigma());
            for v in [pl.tournaments.len() as i64, pl.games, pl.wins, pl.losses] {
                out.push(',');
                push_int(&mut out, v);
            }
            out.push(',');
            fixed::<2>(&mut out, pl.wins as f64 / pl.games as f64);
            for &t in &tl {
                out.push(',');
                if let Some(team) = pl.teams.get(&t) {
                    csv_field(&mut out, &format!("{} / {}", self.tournaments[t].name, team));
                }
            }
            for &t in &tl {
                out.push(',');
                let s = self.snapshot(t)[p];
                if !(s.mu() == trueskill::MU && s.sigma() == trueskill::SIGMA) {
                    repr(&mut out, s.mu() - 3.0 * s.sigma());
                }
            }
            out.push_str("\r\n");
        }
        write_if_changed(path, out.as_bytes());
    }

    fn render_match_stats(&self, out: &mut String, table: &AggTable, p: Pid, table_type: &str) {
        out.push_str("\n<table class=\"sortable-theme-light\" data-sortable>\n  <thead>\n   <tr>\n    <th>");
        out.push_str(table_type);
        out.push_str("</th>\n    <th>net rating change</th>\n    <th>wins</th>\n    <th>losses</th>\n    <th>win %</th>\n    <th>tournaments</th>\n   </tr>\n  </thead><tbody>\n");
        const IND: &str = "</td>\n                          <td>";
        for (other, a) in &table.order[p] {
            let pct = 100.0 * a.wins as f64 / (a.wins + a.losses) as f64;
            out.push_str("<tr><td>");
            out.push_str(&self.players[*other].name);
            out.push_str(IND);
            fixed::<3>(out, a.net);
            out.push_str(IND);
            push_int(out, a.wins);
            out.push_str(IND);
            push_int(out, a.losses);
            out.push_str(IND);
            fixed::<3>(out, pct);
            out.push_str(IND);
            for (k, r) in table.ranks(a).enumerate() {
                let t = self.by_rank[r];
                if k > 0 {
                    out.push(' ');
                }
                out.push_str(&self.tournaments[t].name);
            }
            out.push_str("</td>\n                       </tr>\n");
        }
        out.push_str("</tbody></table>");
    }

    fn render_player(&self, p: Pid) -> String {
        let pl = &self.players[p];
        let mut out = String::with_capacity(64 * 1024);
        let _ = write!(
            out,
            "<html><head><title>{}'s KQ player page</title>\n                    <meta name=\"robots\" content=\"noindex\" />\n                    <script src=\"https://cdn.plot.ly/plotly-latest.min.js\"></script>\n                    <link rel=\"stylesheet\" href=\"sortable-theme-light.css\" />\n              </head>\n              <body>",
            pl.name
        );
        // trueskill graph
        let ts = self.sort_by_date(&pl.tournaments);
        out.push_str("<div id=\"trueskill_graph\"></div> \n<script>Plotly.newPlot(\"trueskill_graph\", [{\"x\": [");
        for (i, &t) in ts.iter().enumerate() {
            if i > 0 {
                out.push_str(", ");
            }
            json_str(&mut out, &self.tournaments[t].name);
        }
        out.push_str("], \"y\": [");
        for (i, &t) in ts.iter().enumerate() {
            if i > 0 {
                out.push_str(", ");
            }
            repr(&mut out, self.snapshot(t)[p].mu());
        }
        out.push_str("], \"error_y\": {\"type\": \"data\", \"array\": [");
        for (i, &t) in ts.iter().enumerate() {
            if i > 0 {
                out.push_str(", ");
            }
            repr(&mut out, self.snapshot(t)[p].sigma() * 3.0);
        }
        out.push_str("], \"visible\": \"true\"}}])</script> \n");
        self.render_match_stats(&mut out, self.by_teammate.as_ref().unwrap(), p, "teammate");
        self.render_match_stats(&mut out, self.by_opponent.as_ref().unwrap(), p, "opponent");
        out.push_str("<script src=\"sortable.min.js\"></script></body></html>");
        out
    }

    fn print_known_tournaments(&self) {
        let mut years: Vec<i32> = self.tournaments.iter().filter_map(|t| t.date.map(|d| d.0)).collect();
        years.sort();
        years.dedup();
        for y in years {
            let ts: Vec<Tid> =
                (0..self.tournaments.len()).filter(|&t| self.tournaments[t].date.map(|d| d.0) == Some(y)).collect();
            let names: Vec<String> =
                self.sort_by_date(&ts).iter().map(|&t| format!("'{}'", self.tournaments[t].name)).collect();
            println!("{y}: [{}]", names.join(", "));
        }
    }

    fn rating_at(&self, snapshot: &str, player: &str) -> G {
        self.snapshot(self.tournament_idx[snapshot])[self.player_idx[player]]
    }

    fn snapshot(&self, t: Tid) -> &[G] {
        let s = &self.snapshots[t];
        assert!(!s.is_empty(), "no snapshot for tournament {}", self.tournaments[t].name);
        s
    }
}

fn main() {
    let t0 = Instant::now();
    let root: PathBuf = std::env::args()
        .nth(1)
        .map(PathBuf::from)
        .unwrap_or_else(|| Path::new(env!("CARGO_MANIFEST_DIR")).join(".."));
    let src = root.join("KQTrueSkill");
    let docs = root.join("docs");
    let mut timings: Vec<(&str, f64)> = Vec::new();
    let mut lap = Instant::now();
    let mut mark = |name: &'static str, lap: &mut Instant| {
        timings.push((name, lap.elapsed().as_secs_f64() * 1e3));
        *lap = Instant::now();
    };

    let mut h = History::default();
    for (pf, mf) in DATASETS {
        h.ingest_players(&src.join(pf));
        h.ingest_matches(&src.join(mf));
    }
    mark("ingest", &mut lap);
    h.calculate();
    mark("trueskill", &mut lap);

    h.print_known_tournaments();
    println!("\n*************************\n");
    for p in &h.incomplete_players {
        println!("{p}");
    }

    // Aggregate teammate/opponent stats on two threads while writing the CSV.
    let csv_path = root.join("PlayerSkill.csv");
    let (tm, op) = std::thread::scope(|s| {
        let tm = s.spawn(|| h.aggregate(false));
        let op = s.spawn(|| h.aggregate(true));
        h.write_player_ratings(&csv_path);
        (tm.join().unwrap(), op.join().unwrap())
    });
    h.by_teammate = Some(tm);
    h.by_opponent = Some(op);
    mark("csv + aggregates", &mut lap);

    let dan = h.ratings[h.player_idx["Dan Shupp"]];
    let wilk = h.ratings[h.player_idx["Andrew Wilkening"]];
    println!(
        "win probablity, 5 Dans vs 5 Wilks {}",
        repr_s(trueskill::win_probability(&[dan; 5], &[wilk; 5]))
    );
    let ni_howdy: Vec<G> = ["Woody Stanfield", "Helen Lau", "Dan Barron", "Nick Davis", "Andrew Quang"]
        .iter()
        .map(|p| h.rating_at("BB4", p))
        .collect();
    let clean: Vec<G> = ["Sam Beckman", "Prashant Sridhar", "Brian Wong", "Andrew Kelley", "Carissa Phong"]
        .iter()
        .map(|p| h.rating_at("BB3", p))
        .collect();
    println!(
        "win probability, BB4 Ni Howdy vs BB3 CLEAN = {}",
        repr_s(trueskill::win_probability(&ni_howdy, &clean))
    );

    std::fs::create_dir_all(&docs).unwrap();
    std::fs::copy(src.join("js/sortable.min.js"), docs.join("sortable.min.js")).unwrap();
    std::fs::copy(src.join("css/sortable-theme-light.css"), docs.join("sortable-theme-light.css")).unwrap();

    // Render + write player pages in parallel.
    let players = h.sorted_players();
    let nthreads = std::thread::available_parallelism().map(|n| n.get()).unwrap_or(1).min(8);
    let chunk = players.len().div_ceil(nthreads).max(1);
    let written = std::sync::atomic::AtomicUsize::new(0);
    std::thread::scope(|s| {
        for part in players.chunks(chunk) {
            let h = &h;
            let docs = &docs;
            let written = &written;
            s.spawn(move || {
                for &p in part {
                    let html = h.render_player(p);
                    let path = docs.join(format!("{}.html", h.players[p].name));
                    // Skip unchanged pages: rewriting 30MB of HTML costs far
                    // more than reading it back from the page cache.
                    if write_if_changed(&path, html.as_bytes()) {
                        written.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                    }
                }
            });
        }
    });
    mark("player pages", &mut lap);
    eprintln!("player pages: {} of {} changed", written.into_inner(), players.len());

    let old = std::fs::read(src.join("PlayerSkill.old.csv")).ok();
    let new = std::fs::read(&csv_path).unwrap();
    println!("{}", if old.as_deref() == Some(&new[..]) { "Files are same" } else { "Files are different" });

    let total = t0.elapsed().as_secs_f64() * 1e3;
    let summary: Vec<String> = timings.iter().map(|(n, ms)| format!("{n} {ms:.1}ms")).collect();
    eprintln!("timing: {} | total {total:.1}ms", summary.join(", "));
}
