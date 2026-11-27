//! Two-team TrueSkill, ported from the Python `trueskill` 0.4.5 package.
//!
//! The Python library builds a generic factor graph with dict-keyed messages
//! for every `rate()` call. For two teams the message schedule is fixed, so we
//! run exactly the same sequence of Gaussian operations on flat arrays. The
//! floating point operations (including the library's own erfc/erfcinv
//! approximations) are performed in the same order, so results match the
//! Python implementation bit for bit.

// The library's approximation constants are kept verbatim for bit parity.
#![allow(clippy::approx_constant, clippy::excessive_precision)]

pub const MU: f64 = 25.0;
pub const SIGMA: f64 = MU / 3.0;
pub const BETA: f64 = SIGMA / 2.0;
pub const TAU: f64 = SIGMA / 100.0;
const DELTA: f64 = 0.0001;

// Python's `x ** y` calls libm pow(). LLVM rewrites pow(x, 2.0) as x * x,
// which can differ from glibc's pow in the last bit, so hide the exponent.
use std::hint::black_box;

/// Fraction of an ULP the exact result must be from a rounding boundary for
/// the fast paths below. glibc documents pow's worst-case error as 0.54 ULP,
/// so if the exact value is within 0.45 ULP of our candidate, every other
/// double is > 0.55 ULP away and glibc must return the candidate too.
const SAFE_ULPS: f64 = 0.45;

#[inline]
fn ulp(x: f64) -> f64 {
    f64::from_bits(x.to_bits() + 1) - x
}

#[inline]
fn is_easy(x: f64) -> bool {
    // positive normal, not a power of two (where the ULP changes size)
    x.is_normal() && x > 0.0 && (x.to_bits() & ((1u64 << 52) - 1)) != 0 && x < 1e300 && x > 1e-300
}

/// Bit-identical to glibc `pow(x, 2.0)` (i.e. Python `x ** 2`).
#[inline]
pub fn pow2(x: f64) -> f64 {
    let hi = x * x;
    if is_easy(hi) {
        let lo = x.mul_add(x, -hi); // x*x == hi + lo exactly
        if lo.abs() < SAFE_ULPS * ulp(hi) {
            return hi;
        }
    }
    x.powf(black_box(2.0))
}

/// Bit-identical to glibc `pow(x, -2.0)` (i.e. Python `x ** -2`).
#[inline]
pub fn pow_m2(x: f64) -> f64 {
    let h = x * x;
    if is_easy(h) {
        let l = x.mul_add(x, -h); // x*x == h + l exactly
        let q = 1.0 / h;
        if is_easy(q) {
            // 1/(h+l) = q + q*(1 - q*h - q*l)/(1 + l/h); the residual
            // 1 - q*h is exact with fma, the rest is second order.
            let r = (-q).mul_add(h, 1.0) - q * l;
            let c = q * r;
            if c.abs() < SAFE_ULPS * ulp(q) {
                return q;
            }
        }
    }
    x.powf(black_box(-2.0))
}

/// Gaussian in natural parameters (precision `pi`, precision-adjusted mean `tau`).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct G {
    pub pi: f64,
    pub tau: f64,
}

impl G {
    const ZERO: G = G { pi: 0.0, tau: 0.0 };

    /// Equivalent of `Gaussian(mu, sigma)` / `Rating(mu, sigma)`.
    pub fn new(mu: f64, sigma: f64) -> G {
        let pi = pow_m2(sigma);
        G { pi, tau: pi * mu }
    }

    pub fn default_rating() -> G {
        G::new(MU, SIGMA)
    }

    #[inline]
    pub fn mu(self) -> f64 {
        if self.pi == 0.0 {
            0.0
        } else {
            self.tau / self.pi
        }
    }

    #[inline]
    pub fn sigma(self) -> f64 {
        if self.pi != 0.0 {
            (1.0 / self.pi).sqrt()
        } else {
            f64::INFINITY
        }
    }

    #[inline]
    fn mul(self, o: G) -> G {
        G { pi: self.pi + o.pi, tau: self.tau + o.tau }
    }

    #[inline]
    fn div(self, o: G) -> G {
        G { pi: self.pi - o.pi, tau: self.tau - o.tau }
    }
}

#[inline]
fn delta(a: G, b: G) -> f64 {
    let pi_delta = (a.pi - b.pi).abs();
    if pi_delta == f64::INFINITY {
        return 0.0;
    }
    let t = (a.tau - b.tau).abs();
    let s = pi_delta.sqrt();
    if s > t {
        s
    } else {
        t
    }
}

/// `Variable.update_value`
#[inline]
fn update_value(var: &mut G, msg: &mut G, value: G) -> f64 {
    let old = *msg;
    *msg = value.mul(old).div(*var);
    let d = delta(*var, value);
    *var = value;
    d
}

/// `Variable.update_message`
#[inline]
fn update_message(var: &mut G, msg: &mut G, message: G) -> f64 {
    let old = *msg;
    *msg = message;
    let newv = var.div(old).mul(message);
    let d = delta(*var, newv);
    *var = newv;
    d
}

// ---- statistics backend (trueskill.backends, pure-python default) ----

pub fn erfc(x: f64) -> f64 {
    let z = x.abs();
    let t = 1.0 / (1.0 + z / 2.0);
    let r = t
        * (-z * z - 1.26551223
            + t * (1.00002368
                + t * (0.37409196
                    + t * (0.09678418
                        + t * (-0.18628806
                            + t * (0.27886807
                                + t * (-1.13520398
                                    + t * (1.48851587 + t * (-0.82215223 + t * 0.17087277)))))))))
            .exp();
    if x < 0.0 {
        2.0 - r
    } else {
        r
    }
}

pub fn cdf(x: f64) -> f64 {
    0.5 * erfc(-x / (1.0 * 2f64.sqrt()))
}

fn pdf(x: f64) -> f64 {
    1.0 / (2.0 * std::f64::consts::PI).sqrt() * 1.0 * (-(pow2(x / 1.0) / 2.0)).exp()
}

fn erfcinv(y: f64) -> f64 {
    if y >= 2.0 {
        return -100.0;
    } else if y <= 0.0 {
        return 100.0;
    }
    let zero_point = y < 1.0;
    let y = if zero_point { y } else { 2.0 - y };
    let t = (-2.0 * (y / 2.0).ln()).sqrt();
    let mut x = -0.70711 * ((2.30753 + t * 0.27061) / (1.0 + t * (0.99229 + t * 0.04481)) - t);
    for _ in 0..2 {
        let err = erfc(x) - y;
        x += err / (1.12837916709551257 * (-pow2(x)).exp() - x * err);
    }
    if zero_point {
        x
    } else {
        -x
    }
}

fn ppf(x: f64) -> f64 {
    0.0 - 1.0 * 2f64.sqrt() * erfcinv(2.0 * x)
}

/// `calc_draw_margin(0, size)` (draw_probability is configured as 0).
pub fn draw_margin(size: usize) -> f64 {
    ppf((0.0 + 1.0) / 2.0) * (size as f64).sqrt() * BETA
}

fn v_win(diff: f64, dm: f64) -> f64 {
    let x = diff - dm;
    let denom = cdf(x);
    if denom != 0.0 {
        pdf(x) / denom
    } else {
        -x
    }
}

fn w_win(diff: f64, dm: f64) -> f64 {
    let x = diff - dm;
    let v = v_win(diff, dm);
    let w = v * (v + x);
    if 0.0 < w && w < 1.0 {
        return w;
    }
    panic!("FloatingPointError: w_win out of range (diff={diff}, draw_margin={dm})");
}

/// Reusable scratch space so rating a match does not allocate.
pub struct Rater {
    rating_var: Vec<G>,
    msg_prior: Vec<G>,
    msg_like_r: Vec<G>,
    perf_var: Vec<G>,
    msg_like_p: Vec<G>,
    msg_sum_p: Vec<G>,
    margins: Vec<f64>,
    beta2: f64,
    tau2: f64,
}

impl Default for Rater {
    fn default() -> Self {
        Rater {
            rating_var: Vec::new(),
            msg_prior: Vec::new(),
            msg_like_r: Vec::new(),
            perf_var: Vec::new(),
            msg_like_p: Vec::new(),
            msg_sum_p: Vec::new(),
            margins: Vec::new(),
            beta2: BETA.powf(black_box(2.0)),
            tau2: TAU.powf(black_box(2.0)),
        }
    }
}

impl Rater {
    fn margin(&mut self, size: usize) -> f64 {
        if self.margins.len() <= size {
            self.margins.resize(size + 1, f64::NAN);
        }
        if self.margins[size].is_nan() {
            self.margins[size] = draw_margin(size);
        }
        self.margins[size]
    }

    /// Rate one game where `winner` beat `loser`; ratings are updated in place.
    pub fn rate_win(&mut self, winner: &mut [G], loser: &mut [G]) {
        let n0 = winner.len();
        let n = n0 + loser.len();
        let dm = self.margin(n);
        let (beta2, tau2) = (self.beta2, self.tau2);
        for v in [
            &mut self.rating_var,
            &mut self.msg_prior,
            &mut self.msg_like_r,
            &mut self.perf_var,
            &mut self.msg_like_p,
            &mut self.msg_sum_p,
        ] {
            v.clear();
            v.resize(n, G::ZERO);
        }
        let rating = |i: usize| if i < n0 { winner[i] } else { loser[i - n0] };

        // PriorFactor.down
        for i in 0..n {
            let r = rating(i);
            let sigma = (pow2(r.sigma()) + tau2).sqrt();
            let value = G::new(r.mu(), sigma);
            update_value(&mut self.rating_var[i], &mut self.msg_prior[i], value);
        }
        // LikelihoodFactor.down
        for i in 0..n {
            let msg = self.rating_var[i].div(self.msg_like_r[i]);
            let a = 1.0 / (1.0 + beta2 * msg.pi);
            update_message(
                &mut self.perf_var[i],
                &mut self.msg_like_p[i],
                G { pi: a * msg.pi, tau: a * msg.tau },
            );
        }
        // team perf / diff variables and their messages
        let mut team_perf = [G::ZERO; 2];
        let mut msg_sum_t = [G::ZERO; 2];
        let mut msg_diff_t = [G::ZERO; 2];
        let mut team_diff = G::ZERO;
        let mut msg_diff_d = G::ZERO;
        let mut msg_trunc_d = G::ZERO;
        let ranges = [(0usize, n0), (n0, n)];

        // SumFactor.down for team perf
        for t in 0..2 {
            let (s, e) = ranges[t];
            let m = sum_update((s..e).map(|j| (self.perf_var[j], self.msg_sum_p[j], 1.0)));
            update_message(&mut team_perf[t], &mut msg_sum_t[t], m);
        }

        for _ in 0..10 {
            // team diff down
            let m = sum_update(
                [(team_perf[0], msg_diff_t[0], 1.0), (team_perf[1], msg_diff_t[1], -1.0)].into_iter(),
            );
            update_message(&mut team_diff, &mut msg_diff_d, m);
            // TruncateFactor.up
            let div = team_diff.div(msg_trunc_d);
            let sqrt_pi = div.pi.sqrt();
            let a0 = div.tau / sqrt_pi;
            let a1 = dm * sqrt_pi;
            let v = v_win(a0, a1);
            let w = w_win(a0, a1);
            let denom = 1.0 - w;
            let value = G { pi: div.pi / denom, tau: (div.tau + sqrt_pi * v) / denom };
            let d = update_value(&mut team_diff, &mut msg_trunc_d, value);
            if d <= DELTA {
                break;
            }
        }
        // team diff up(0), up(1)
        let m = sum_update([(team_diff, msg_diff_d, 1.0), (team_perf[1], msg_diff_t[1], 1.0)].into_iter());
        update_message(&mut team_perf[0], &mut msg_diff_t[0], m);
        let m = sum_update([(team_perf[0], msg_diff_t[0], 1.0), (team_diff, msg_diff_d, -1.0)].into_iter());
        update_message(&mut team_perf[1], &mut msg_diff_t[1], m);

        // team perf SumFactor.up(x)
        for t in 0..2 {
            let (s, e) = ranges[t];
            for x in s..e {
                let tp = team_perf[t];
                let ms = msg_sum_t[t];
                let pv = &self.perf_var;
                let mp = &self.msg_sum_p;
                let m = sum_update((s..e).map(|k| {
                    if k == x {
                        (tp, ms, 1.0)
                    } else {
                        (pv[k], mp[k], -1.0)
                    }
                }));
                update_message(&mut self.perf_var[x], &mut self.msg_sum_p[x], m);
            }
        }
        // LikelihoodFactor.up
        for i in 0..n {
            let msg = self.perf_var[i].div(self.msg_like_p[i]);
            let a = 1.0 / (1.0 + beta2 * msg.pi);
            update_message(
                &mut self.rating_var[i],
                &mut self.msg_like_r[i],
                G { pi: a * msg.pi, tau: a * msg.tau },
            );
        }
        for i in 0..n {
            let v = self.rating_var[i];
            let r = G::new(v.mu(), v.sigma());
            if i < n0 {
                winner[i] = r;
            } else {
                loser[i - n0] = r;
            }
        }
    }
}

/// `SumFactor.update`: returns the new message for the target variable.
#[inline]
fn sum_update(items: impl Iterator<Item = (G, G, f64)>) -> G {
    let mut pi_inv = 0.0f64;
    let mut mu = 0.0f64;
    for (val, msg, coeff) in items {
        let div = val.div(msg);
        mu += coeff * div.mu();
        if pi_inv == f64::INFINITY {
            continue;
        }
        if div.pi == 0.0 {
            pi_inv = f64::INFINITY;
        } else {
            // coeff is always +-1 here, so coeff ** 2 == coeff * coeff exactly
            pi_inv += coeff * coeff / div.pi;
        }
    }
    let pi = 1.0 / pi_inv;
    G { pi, tau: pi * mu }
}

/// Python 3.12+ builtin `sum()` over floats (Neumaier compensated summation).
fn py_sum(xs: impl Iterator<Item = f64>) -> f64 {
    let (mut sum, mut c) = (0.0f64, 0.0f64);
    for x in xs {
        let t = sum + x;
        if sum.abs() >= x.abs() {
            c += (sum - t) + x;
        } else {
            c += (x - t) + sum;
        }
        sum = t;
    }
    if c != 0.0 && c.is_finite() {
        sum += c;
    }
    sum
}

/// `KQTrueSkill.win_probability_teams`
pub fn win_probability(team1: &[G], team2: &[G]) -> f64 {
    let sum_mu = |t: &[G]| py_sum(t.iter().map(|r| r.mu()));
    let sum_s2 = |t: &[G]| py_sum(t.iter().map(|r| r.sigma().powf(black_box(2.0))));
    let delta_mu = sum_mu(team1) - sum_mu(team2);
    let sum_sigma = sum_s2(team1) + sum_s2(team2);
    let size = (team1.len() + team2.len()) as f64;
    let denom = (size * BETA.powf(black_box(2.0)) + sum_sigma).sqrt();
    cdf(delta_mu / denom)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn matches_python_library() {
        let mut a = vec![G::default_rating(); 5];
        let mut b = vec![G::new(30.0, 4.0); 4];
        b.push(G::new(5.0, 2.0));
        Rater::default().rate_win(&mut a, &mut b);
        assert_eq!(draw_margin(10), 4.954127858825643e-07);
        assert_eq!((a[0].pi, a[0].tau), (0.015567337454515079, 0.4247313019251228));
        assert_eq!((b[0].pi, b[0].tau), (0.06357294733210214, 1.8737304922785443));
        assert_eq!(b[4].tau, 1.2202402590194321);
    }

    #[test]
    fn fast_pow_matches_libm() {
        let mut seed = 0x9E3779B97F4A7C15u64;
        let mut slow = 0;
        for i in 0..3_000_000u64 {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            // mix of arbitrary doubles and values in the range ratings use
            let x = if i % 2 == 0 {
                f64::from_bits(seed >> 2 | 0x3c00_0000_0000_0000) // ~1e-19..1e19
            } else {
                0.5 + (seed >> 11) as f64 / (1u64 << 53) as f64 * 20.0
            };
            let e2 = x.powf(black_box(2.0));
            let em2 = x.powf(black_box(-2.0));
            assert_eq!(pow2(x).to_bits(), e2.to_bits(), "pow2({x:e})");
            assert_eq!(pow_m2(x).to_bits(), em2.to_bits(), "pow_m2({x:e})");
            if x * x != e2 {
                slow += 1;
            }
        }
        println!("x*x != pow(x,2) in {slow} cases");
    }

    #[test]
    fn last_bit_parity_with_python() {
        let g = |p: u64, t: u64| G { pi: f64::from_bits(p), tau: f64::from_bits(t) };
        let mut a = vec![g(0x3f977408cf4959a9, 0x3fe600650309f2cb); 5];
        let mut b = vec![g(0x3f9dce50896f1de2, 0x3feb8f5428bc27e4); 2];
        b.extend(vec![g(0x3f9dce50896f1de2, 0x3feb8f5428bc27e5); 3]);
        Rater::default().rate_win(&mut a, &mut b);
        // expected values from the Python trueskill 0.4.5 library
        assert_eq!(a[2], g(0x3f98a00ee4d5ac63, 0x3fe82658c42c3a40));
        assert_eq!(a[0], g(0x3f98a00ee4d5ac63, 0x3fe82658c42c3a41));
        assert_eq!(b[0], g(0x3f9ef691c3576a25, 0x3feb97991fd0270e));
        assert_eq!(b[4], g(0x3f9ef691c3576a25, 0x3feb97991fd0270f));
    }
}
