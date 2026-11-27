// cargo run --release --example bench_rate
#[path = "../src/trueskill.rs"]
#[allow(dead_code)]
mod trueskill;
use trueskill::{Rater, G};
fn main() {
    let mut rater = Rater::default();
    let mut a = vec![G::default_rating(); 5];
    let mut b = vec![G::new(30.0, 4.0); 5];
    let t = std::time::Instant::now();
    for i in 0..9675 {
        if i % 2 == 0 { rater.rate_win(&mut a, &mut b) } else { rater.rate_win(&mut b, &mut a) }
    }
    println!("9675 rates: {:?}  ({:?})", t.elapsed(), a[0]);
}
