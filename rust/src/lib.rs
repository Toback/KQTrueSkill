//! Progressive (predict-then-update) rating runs for KQTrueSkill, run over many
//! hyperparameter configs in parallel.
//!
//! Games come in as flat arrays (see kqtrueskill/fast.py). Each game has 10 seats in
//! `Team.members()` order: blue queen, 4 blue drones, gold queen, 4 gold drones.
//! `keys` holds a dense rating-key index per seat (one array per keying: split by role
//! or one rating per user). Elo, WengLin and SideRate repeat the Python arithmetic in
//! the same order, so their predictions match the Python raters to the last bit or so.
//! RollingLogistic solves the same L2 logistic regression as scikit-learn, but to a
//! tighter tolerance with warm-started Newton-CG.

use numpy::{PyArray2, PyReadonlyArray1, PyReadonlyArray2};
use pyo3::prelude::*;
use rayon::prelude::*;

mod logistic;

pub const SEATS: usize = 10;
pub const QUEEN_SEATS: [usize; 2] = [0, 5];

#[inline]
pub fn sigmoid(x: f64) -> f64 {
    1.0 / (1.0 + (-x).exp())
}

#[inline]
fn is_queen(seat: usize) -> bool {
    seat == 0 || seat == 5
}

/// The game stream, shared by every config.
pub struct Games<'a> {
    pub n: usize,
    pub keys_split: &'a [i64], // n * 10, (user, role) index
    pub keys_any: &'a [i64],   // n * 10, user index
    pub n_split: usize,
    pub n_any: usize,
    pub map: &'a [i64],
    pub n_maps: usize,
    pub day: &'a [f64],
    pub y: &'a [f64], // 1.0 if blue won
}

impl<'a> Games<'a> {
    fn keys(&self, split: bool) -> (&'a [i64], usize) {
        if split {
            (self.keys_split, self.n_split)
        } else {
            (self.keys_any, self.n_any)
        }
    }
}

// ---------------------------------------------------------------- SideRate

pub fn side_rate(g: &Games, prior: f64, per_map: bool, map_prior: f64) -> Vec<f64> {
    let (mut wins, mut n) = (0.0f64, 0.0f64);
    let mut map_wins = vec![0.0f64; g.n_maps];
    let mut map_n = vec![0.0f64; g.n_maps];
    let mut out = Vec::with_capacity(g.n);
    for i in 0..g.n {
        let m = g.map[i] as usize;
        let mut p = (wins + 0.5 * prior) / (n + prior);
        if per_map {
            p = (map_wins[m] + map_prior * p) / (map_n[m] + map_prior);
        }
        out.push(p);
        wins += g.y[i];
        n += 1.0;
        map_wins[m] += g.y[i];
        map_n[m] += 1.0;
    }
    out
}

// ---------------------------------------------------------------- Elo

pub fn elo(g: &Games, k_drone: f64, k_queen: f64, k_side: f64, split: bool) -> Vec<f64> {
    let (keys, nk) = g.keys(split);
    let mut r = vec![0.0f64; nk];
    let mut side = vec![0.0f64; g.n_maps];
    let mut out = Vec::with_capacity(g.n);
    for i in 0..g.n {
        let k = &keys[i * SEATS..(i + 1) * SEATS];
        let m = g.map[i] as usize;
        let mut sb = 0.0;
        for s in 0..5 {
            sb += r[k[s] as usize];
        }
        let mut sg = 0.0;
        for s in 5..10 {
            sg += r[k[s] as usize];
        }
        let p = sigmoid(sb - sg + side[m]);
        out.push(p);
        let resid = g.y[i] - p;
        for s in 0..SEATS {
            let kk = if is_queen(s) { k_queen } else { k_drone };
            let signed = if s < 5 { kk } else { -kk };
            r[k[s] as usize] += signed * resid;
        }
        side[m] += k_side * resid;
    }
    out
}

// ---------------------------------------------------------------- Weng-Lin

pub struct WengLinParams {
    pub sigma0: f64,
    pub sigma0_queen: f64,
    pub tau: f64,
    pub tau_day: f64,
    pub queen_weight: f64,
    pub k_side: f64,
    pub split: bool,
}

const BETA: f64 = 1.0;
const KAPPA: f64 = 1e-4;

pub fn weng_lin(g: &Games, p: &WengLinParams) -> Vec<f64> {
    let (keys, nk) = g.keys(p.split);
    let tau2 = p.tau * p.tau;
    let tau_day2 = p.tau_day * p.tau_day;
    let var0 = [p.sigma0 * p.sigma0, p.sigma0_queen * p.sigma0_queen]; // drone, queen
    let mut seen = vec![false; nk];
    let mut mu = vec![0.0f64; nk];
    let mut var = vec![0.0f64; nk];
    let mut last = vec![0.0f64; nk];
    let mut side = vec![0.0f64; g.n_maps];
    let mut out = Vec::with_capacity(g.n);
    let mut pm = [0.0f64; SEATS];
    let mut pv = [0.0f64; SEATS];
    let weight = |s: usize| if is_queen(s) { p.queen_weight } else { 1.0 };
    for i in 0..g.n {
        let k = &keys[i * SEATS..(i + 1) * SEATS];
        let m = g.map[i] as usize;
        let day = g.day[i];
        for s in 0..SEATS {
            let kk = k[s] as usize;
            if seen[kk] {
                pm[s] = mu[kk];
                pv[s] = var[kk] + tau_day2 * f64::max(0.0, day - last[kk]);
            } else {
                pm[s] = 0.0;
                pv[s] = var0[is_queen(s) as usize];
            }
        }
        // team means and variances, summed in seat order as Python's sum()
        let mut tm = [0.0f64; 2];
        let mut tv = [0.0f64; 2];
        for t in 0..2 {
            for s in t * 5..t * 5 + 5 {
                let w = weight(s);
                tm[t] += w * pm[s];
            }
            for s in t * 5..t * 5 + 5 {
                let w = weight(s);
                tv[t] += w * w * (pv[s] + tau2);
            }
        }
        let c = (tv[0] + tv[1] + 2.0 * BETA * BETA).sqrt();
        let z = (tm[0] - tm[1]) / c;
        let pred = sigmoid(z + side[m]);
        out.push(pred);
        let side_resid = g.y[i] - pred;
        let p_blue = sigmoid(z);
        for t in 0..2 {
            let (score, pt) = if t == 0 { (g.y[i], p_blue) } else { (1.0 - g.y[i], 1.0 - p_blue) };
            let team_var = tv[t];
            let omega = team_var / c * (score - pt);
            let delta = team_var.sqrt() / c * team_var / (c * c) * pt * (1.0 - pt);
            for s in t * 5..t * 5 + 5 {
                let w = weight(s);
                let v = pv[s] + tau2;
                let share = w * w * v / team_var;
                let kk = k[s] as usize;
                mu[kk] = if w != 0.0 { pm[s] + share / w * omega } else { pm[s] };
                var[kk] = v * f64::max(1.0 - share * delta, KAPPA);
                last[kk] = day;
                seen[kk] = true;
            }
        }
        side[m] += p.k_side * side_resid;
    }
    out
}

// ---------------------------------------------------------------- Python bindings

fn get(cfg: &[f64], i: usize) -> f64 {
    cfg[i]
}

#[allow(clippy::too_many_arguments)]
#[pyfunction]
#[pyo3(signature = (rater, configs, keys_split, keys_any, n_split, n_any, map, n_maps, day, y))]
fn run_configs<'py>(
    py: Python<'py>,
    rater: &str,
    configs: PyReadonlyArray2<'py, f64>,
    keys_split: PyReadonlyArray1<'py, i64>,
    keys_any: PyReadonlyArray1<'py, i64>,
    n_split: usize,
    n_any: usize,
    map: PyReadonlyArray1<'py, i64>,
    n_maps: usize,
    day: PyReadonlyArray1<'py, f64>,
    y: PyReadonlyArray1<'py, f64>,
) -> PyResult<Bound<'py, PyArray2<f64>>> {
    let cfg = configs.as_array().to_owned();
    let ks = keys_split.as_slice()?.to_vec();
    let ka = keys_any.as_slice()?.to_vec();
    let mp = map.as_slice()?.to_vec();
    let dy = day.as_slice()?.to_vec();
    let yy = y.as_slice()?.to_vec();
    let n = yy.len();
    if ks.len() != n * SEATS || ka.len() != n * SEATS || mp.len() != n || dy.len() != n {
        return Err(pyo3::exceptions::PyValueError::new_err("array lengths disagree"));
    }
    let rater = rater.to_string();
    let rows: Vec<Vec<f64>> = cfg.rows().into_iter().map(|r| r.to_vec()).collect();
    let result: Result<Vec<Vec<f64>>, String> = py.detach(|| {
        let g = Games {
            n,
            keys_split: &ks,
            keys_any: &ka,
            n_split,
            n_any,
            map: &mp,
            n_maps,
            day: &dy,
            y: &yy,
        };
        rows.par_iter()
            .map(|c| match rater.as_str() {
                // config column order is fixed by fast.py
                "SideRate" => Ok(side_rate(&g, get(c, 0), get(c, 1) != 0.0, get(c, 2))),
                "Elo" => Ok(elo(&g, get(c, 0), get(c, 1), get(c, 2), get(c, 3) != 0.0)),
                "WengLin" => Ok(weng_lin(
                    &g,
                    &WengLinParams {
                        sigma0: get(c, 0),
                        sigma0_queen: get(c, 1),
                        tau: get(c, 2),
                        tau_day: get(c, 3),
                        queen_weight: get(c, 4),
                        k_side: get(c, 5),
                        split: get(c, 6) != 0.0,
                    },
                )),
                "RollingLogistic" => Ok(logistic::rolling_logistic(
                    &g,
                    get(c, 0),
                    get(c, 1),
                    get(c, 2),
                    get(c, 3) as usize,
                )),
                other => Err(format!("unknown rater {other}")),
            })
            .collect()
    });
    let result = result.map_err(pyo3::exceptions::PyValueError::new_err)?;
    Ok(PyArray2::from_vec2(py, &result)?)
}

#[pymodule]
fn kqrate(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(run_configs, m)?)?;
    Ok(())
}
