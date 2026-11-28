//! RollingLogistic: L2 logistic regression on +/-1 seat indicators, refit every few games.
//!
//! Minimises  C * sum_i s_i * logloss(y_i, x_i.beta + b) + 0.5 * |beta|^2  (intercept b
//! unpenalised), the problem scikit-learn's lbfgs solver solves, with sample weights
//! s_i = w_i * n / sum(w), w_i = exp(-age_i / halflife). Each refit warm-starts from the
//! previous solution, which is close: between refits only `refit_every` rows are added
//! and the relative weights of old rows do not change.

use crate::{sigmoid, Games, SEATS};
use rayon::prelude::*;

const W: usize = SEATS + 1;

struct Problem<'a> {
    /// row i's columns are cols[i*W..(i+1)*W]: ten seats then the map; values are `vals`
    cols: &'a [u32],
    vals: [f64; W],
    y: &'a [f64],
    sw: &'a [f64],
    c: f64,
    /// coefficients 0..d are penalised; index d is the intercept
    d: usize,
    /// columns block_start..d plus the intercept form the dense preconditioner block
    /// (the map columns, which sum to the intercept column)
    block_start: usize,
}

#[inline]
fn log1pexp(z: f64) -> f64 {
    // log(1 + exp(z)), stable
    if z > 0.0 {
        z + (-z).exp().ln_1p()
    } else {
        z.exp().ln_1p()
    }
}

#[inline]
fn dot(a: &[f64], b: &[f64]) -> f64 {
    a.iter().zip(b).map(|(x, y)| x * y).sum()
}

impl<'a> Problem<'a> {
    /// z = X w + intercept, with w of length d + 1.
    fn margins(&self, w: &[f64], z: &mut [f64]) {
        let b = w[self.d];
        for i in 0..self.y.len() {
            let mut s = b;
            let row = &self.cols[i * W..(i + 1) * W];
            for e in 0..W {
                s += w[row[e] as usize] * self.vals[e];
            }
            z[i] = s;
        }
    }

    fn loss(&self, w: &[f64], z: &[f64]) -> f64 {
        let mut f = 0.0;
        for i in 0..z.len() {
            let t = if self.y[i] > 0.5 { -z[i] } else { z[i] };
            f += self.sw[i] * log1pexp(t);
        }
        self.c * f + 0.5 * dot(&w[..self.d], &w[..self.d])
    }

    /// Gradient into g (length d + 1); h_i = C s_i p_i (1 - p_i), the Hessian's row weights.
    fn grad(&self, w: &[f64], z: &[f64], g: &mut [f64], h: &mut [f64]) {
        g[..self.d].copy_from_slice(&w[..self.d]);
        g[self.d] = 0.0;
        for i in 0..z.len() {
            let p = sigmoid(z[i]);
            let r = self.c * self.sw[i] * (p - self.y[i]);
            h[i] = self.c * self.sw[i] * p * (1.0 - p);
            g[self.d] += r;
            let row = &self.cols[i * W..(i + 1) * W];
            for e in 0..W {
                g[row[e] as usize] += r * self.vals[e];
            }
        }
    }

    /// Adds X' diag(h) X v over rows lo..hi into out (no penalty term).
    fn hess_vec_rows(&self, h: &[f64], v: &[f64], lo: usize, hi: usize, out: &mut [f64]) {
        let vb = v[self.d];
        for i in lo..hi {
            let row = &self.cols[i * W..(i + 1) * W];
            let mut s = vb;
            for e in 0..W {
                s += v[row[e] as usize] * self.vals[e];
            }
            let t = h[i] * s;
            out[self.d] += t;
            for e in 0..W {
                out[row[e] as usize] += t * self.vals[e];
            }
        }
    }

    /// (H v). Large problems split rows into fixed chunks summed in order, so the result
    /// does not depend on thread scheduling; the chunks run in parallel when threads are
    /// idle (a single slow config then still uses the machine).
    fn hess_vec(&self, h: &[f64], v: &[f64], out: &mut [f64]) {
        let n = self.y.len();
        out[..self.d].copy_from_slice(&v[..self.d]);
        out[self.d] = 0.0;
        if n < 2 * HVP_CHUNK {
            self.hess_vec_rows(h, v, 0, n, out);
            return;
        }
        let parts: Vec<Vec<f64>> = (0..n.div_ceil(HVP_CHUNK))
            .into_par_iter()
            .map(|c| {
                let mut part = vec![0.0; self.d + 1];
                self.hess_vec_rows(h, v, c * HVP_CHUNK, ((c + 1) * HVP_CHUNK).min(n), &mut part);
                part
            })
            .collect();
        for part in &parts {
            for (o, x) in out.iter_mut().zip(part) {
                *o += x;
            }
        }
    }
}

const HVP_CHUNK: usize = 4096;

/// Jacobi preconditioner, except a dense inverse for the map columns + intercept block.
struct Precond {
    diag: Vec<f64>,
    start: usize,
    k: usize,
    inv: Vec<f64>, // k x k
}

impl Precond {
    fn new(p: &Problem, h: &[f64]) -> Precond {
        let dd = p.d + 1;
        let mut diag = vec![1.0; dd];
        diag[p.d] = 0.0;
        let start = p.block_start;
        let k = p.d - start + 1;
        let mut block = vec![0.0; k * k];
        for i in 0..k - 1 {
            block[i * k + i] = 1.0; // L2 penalty on map columns
        }
        let bi = |j: usize| if j == p.d { Some(k - 1) } else if j >= start { Some(j - start) } else { None };
        for i in 0..p.y.len() {
            let row = &p.cols[i * W..(i + 1) * W];
            for e in 0..W {
                diag[row[e] as usize] += h[i] * p.vals[e] * p.vals[e];
            }
            // block entries: map columns of this row, and the intercept (value 1)
            let mut cols: [(usize, f64); 4] = [(k - 1, 1.0); 4];
            let mut nc = 1;
            for e in 0..W {
                if let Some(a) = bi(row[e] as usize) {
                    if nc < 4 {
                        cols[nc] = (a, p.vals[e]);
                        nc += 1;
                    }
                }
            }
            for x in 0..nc {
                for y in 0..nc {
                    block[cols[x].0 * k + cols[y].0] += h[i] * cols[x].1 * cols[y].1;
                }
            }
        }
        block[k * k - 1] += 1e-12;
        Precond { diag, start, k, inv: invert(block, k) }
    }

    fn apply(&self, r: &[f64], out: &mut [f64]) {
        let (s, k) = (self.start, self.k);
        for j in 0..s {
            out[j] = r[j] / self.diag[j];
        }
        let rb = |a: usize| r[s + a]; // block coordinates are contiguous: maps then intercept
        for a in 0..k {
            let mut acc = 0.0;
            for c in 0..k {
                acc += self.inv[a * k + c] * rb(c);
            }
            out[s + a] = acc;
        }
    }
}

/// Inverse of a small symmetric positive definite matrix (Gauss-Jordan).
fn invert(mut a: Vec<f64>, k: usize) -> Vec<f64> {
    let mut inv = vec![0.0; k * k];
    for i in 0..k {
        inv[i * k + i] = 1.0;
    }
    for col in 0..k {
        let piv = (col..k).max_by(|&x, &y| a[x * k + col].abs().total_cmp(&a[y * k + col].abs())).unwrap();
        for c in 0..k {
            a.swap(col * k + c, piv * k + c);
            inv.swap(col * k + c, piv * k + c);
        }
        let d = a[col * k + col];
        for c in 0..k {
            a[col * k + c] /= d;
            inv[col * k + c] /= d;
        }
        for row in 0..k {
            if row != col {
                let f = a[row * k + col];
                if f != 0.0 {
                    for c in 0..k {
                        a[row * k + c] -= f * a[col * k + c];
                        inv[row * k + c] -= f * inv[col * k + c];
                    }
                }
            }
        }
    }
    inv
}

/// Newton-CG from w (warm start), with Armijo backtracking. Stops once the Newton
/// decrement g'H^-1 g (about twice the remaining excess objective) is below `dec_tol`.
fn solve(p: &Problem, w: &mut Vec<f64>, dec_tol: f64) -> (usize, usize) {
    let (mut n_newton, mut n_cg) = (0usize, 0usize);
    let dd = p.d + 1;
    let n = p.y.len();
    let mut z = vec![0.0; n];
    let mut h = vec![0.0; n];
    let mut g = vec![0.0; dd];
    let (mut s, mut r, mut zr, mut q, mut hq) = (vec![0.0; dd], vec![0.0; dd], vec![0.0; dd], vec![0.0; dd], vec![0.0; dd]);
    let mut w_new = vec![0.0; dd];
    let mut z_new = vec![0.0; n];
    p.margins(w, &mut z);
    let mut f = p.loss(w, &z);
    for _ in 0..50 {
        p.grad(w, &z, &mut g, &mut h);
        let pc = Precond::new(p, &h);
        // PCG on H s = -g, to a relative residual of CG_RTOL
        let gnorm = dot(&g, &g).sqrt();
        if gnorm == 0.0 {
            break;
        }
        let cg_rtol = cg_rtol();
        for j in 0..dd {
            s[j] = 0.0;
            r[j] = -g[j];
        }
        pc.apply(&r, &mut zr);
        q.copy_from_slice(&zr);
        let mut rz = dot(&r, &zr);
        n_newton += 1;
        for _ in 0..500 {
            n_cg += 1;
            p.hess_vec(&h, &q, &mut hq);
            let qhq = dot(&q, &hq);
            if qhq <= 0.0 {
                break;
            }
            let alpha = rz / qhq;
            for j in 0..dd {
                s[j] += alpha * q[j];
                r[j] -= alpha * hq[j];
            }
            if dot(&r, &r).sqrt() <= cg_rtol * gnorm {
                break;
            }
            pc.apply(&r, &mut zr);
            let rz_new = dot(&r, &zr);
            let beta = rz_new / rz;
            rz = rz_new;
            for j in 0..dd {
                q[j] = zr[j] + beta * q[j];
            }
        }
        let slope = dot(&g, &s); // = -(Newton decrement), for an exact solve
        if std::env::var("KQ_RL_TRACE").is_ok() {
            eprintln!("  n={} newton {} gnorm {:.3e} dec {:.3e} cg {}", n, n_newton, gnorm, -slope, n_cg);
        }
        if slope >= 0.0 {
            break;
        }
        let mut step = 1.0;
        loop {
            for j in 0..dd {
                w_new[j] = w[j] + step * s[j];
            }
            p.margins(&w_new, &mut z_new);
            let f_new = p.loss(&w_new, &z_new);
            if f_new <= f + 1e-4 * step * slope {
                std::mem::swap(w, &mut w_new);
                std::mem::swap(&mut z, &mut z_new);
                f = f_new;
                break;
            }
            if step < 1e-10 {
                return (n_newton, n_cg); // no progress possible at floating-point precision
            }
            step *= 0.5;
        }
        if -slope <= dec_tol && step == 1.0 {
            break;
        }
    }
    (n_newton, n_cg)
}

fn cg_rtol() -> f64 { std::env::var("KQ_RL_CG").ok().and_then(|v| v.parse().ok()).unwrap_or(0.03) }

pub fn rolling_logistic(g: &Games, c: f64, queen_scale: f64, halflife: f64, refit_every: usize) -> Vec<f64> {
    let refit_every = refit_every.max(1);
    let d = g.n_split + g.n_maps;
    let mut cols: Vec<u32> = Vec::with_capacity(g.n * W);
    let mut vals = [1.0f64; W];
    let mut ys: Vec<f64> = Vec::with_capacity(g.n);
    let mut sw: Vec<f64> = Vec::with_capacity(g.n);
    let mut w: Vec<f64> = vec![0.0; d + 1]; // coefficients, then the intercept
    let mut fitted = false;
    let (mut n_pos, mut n_neg) = (0usize, 0usize);
    let mut out = Vec::with_capacity(g.n);
    let mut stats = (0usize, 0usize, 0usize);
    for i in 0..g.n {
        let k = &g.keys_split[i * SEATS..(i + 1) * SEATS];
        let mcol = g.n_split + g.map[i] as usize;
        let value = |s: usize| {
            let v = if s == 0 || s == 5 { queen_scale } else { 1.0 };
            if s < 5 { v } else { -v }
        };
        if !fitted {
            out.push(0.5);
        } else {
            // columns first seen after the last fit have beta = 0
            let mut zz = 0.0;
            for s in 0..SEATS {
                zz += w[k[s] as usize] * value(s);
            }
            zz += w[mcol];
            out.push(sigmoid(w[d] + zz));
        }
        for s in 0..SEATS {
            cols.push(k[s] as u32);
            vals[s] = value(s);
        }
        cols.push(mcol as u32);
        ys.push(g.y[i]);
        if g.y[i] > 0.5 { n_pos += 1 } else { n_neg += 1 }
        let n = ys.len();
        if n % refit_every == 0 && n_pos > 0 && n_neg > 0 {
            let last = g.day[i];
            sw.clear();
            if halflife.is_finite() {
                sw.extend(g.day[..n].iter().map(|t| (-(last - t) / halflife).exp()));
            } else {
                sw.resize(n, 1.0);
            }
            let total: f64 = sw.iter().sum();
            let scale = n as f64 / total;
            for x in sw.iter_mut() {
                *x *= scale;
            }
            let prob = Problem { cols: &cols, vals, y: &ys, sw: &sw, c, d,
                                 block_start: g.n_split };
            // excess objective / C bounds the h-weighted squared error of the margins
            let (nn, nc) = solve(&prob, &mut w, dec_tol() * c);
            stats.0 += 1;
            stats.1 += nn;
            stats.2 += nc;
            fitted = true;
        }
    }
    if std::env::var("KQ_RL_DEBUG").is_ok() {
        eprintln!("rolling logistic: {} fits, {} newton, {} cg", stats.0, stats.1, stats.2);
    }
    out
}

fn dec_tol() -> f64 {
    std::env::var("KQ_RL_TOL").ok().and_then(|v| v.parse().ok()).unwrap_or(1e-6)
}
