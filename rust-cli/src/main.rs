use serde::{Deserialize, Serialize};
use std::{env, fs, process};

#[derive(Debug, Deserialize, Serialize)]
pub struct CaseResult {
    pub id: String,
    pub r#match: bool,
}

#[derive(Debug, Deserialize, Serialize)]
pub struct EvalRun {
    pub accuracy: f64,
    #[serde(default)]
    pub results: Vec<CaseResult>,
}

#[derive(Debug, Serialize, PartialEq)]
pub struct DiffSummary {
    pub baseline_accuracy: f64,
    pub current_accuracy: f64,
    pub delta: f64,
    pub status: String,
    pub regressions: Vec<String>,
    pub improvements: Vec<String>,
}

pub fn apply_thresholds(delta: f64, warn: f64, crit: f64) -> &'static str {
    if delta < crit {
        "CRITICAL"
    } else if delta < warn {
        "WARNING"
    } else {
        "PASS"
    }
}

pub fn compare_runs(current: &EvalRun, baseline: &EvalRun, warn: f64, crit: f64) -> DiffSummary {
    let mut regressions = Vec::new();
    let mut improvements = Vec::new();

    for cur in &current.results {
        if let Some(base) = baseline.results.iter().find(|b| b.id == cur.id) {
            if base.r#match && !cur.r#match {
                regressions.push(cur.id.clone());
            } else if !base.r#match && cur.r#match {
                improvements.push(cur.id.clone());
            }
        }
    }

    let delta = current.accuracy - baseline.accuracy;
    DiffSummary {
        baseline_accuracy: baseline.accuracy,
        current_accuracy: current.accuracy,
        delta,
        status: apply_thresholds(delta, warn, crit).to_string(),
        regressions,
        improvements,
    }
}

pub fn rolling_drift(history: &[f64], baseline: f64, max_drop: f64) -> (f64, bool) {
    if history.is_empty() {
        return (baseline, false);
    }
    let window: &[f64] = if history.len() > 7 { &history[history.len() - 7..] } else { history };
    let avg = window.iter().sum::<f64>() / (window.len() as f64);
    (avg, (baseline - avg) > max_drop)
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() != 3 {
        eprintln!("Usage: modelproof-cli <current_run.json> <baseline_run.json>");
        process::exit(2);
    }
    let cur: EvalRun = serde_json::from_str(&fs::read_to_string(&args[1]).expect("read current")).expect("parse current");
    let base: EvalRun = serde_json::from_str(&fs::read_to_string(&args[2]).expect("read baseline")).expect("parse baseline");
    let diff = compare_runs(&cur, &base, -0.03, -0.08);
    println!("{}", serde_json::to_string_pretty(&diff).unwrap());
    if diff.status == "CRITICAL" {
        process::exit(1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_thresholds_and_diff() {
        let base = EvalRun {
            accuracy: 0.90,
            results: vec![
                CaseResult { id: "c1".into(), r#match: true },
                CaseResult { id: "c2".into(), r#match: false },
            ],
        };
        let cur = EvalRun {
            accuracy: 0.80,
            results: vec![
                CaseResult { id: "c1".into(), r#match: false },
                CaseResult { id: "c2".into(), r#match: true },
            ],
        };
        let diff = compare_runs(&cur, &base, -0.03, -0.08);
        assert_eq!(diff.status, "CRITICAL");
        assert_eq!(diff.regressions, vec!["c1"]);
        assert_eq!(diff.improvements, vec!["c2"]);
    }

    #[test]
    fn test_rolling_drift_window() {
        let (avg, drifted) = rolling_drift(&[0.90, 0.89, 0.88, 0.85, 0.84, 0.83, 0.82], 0.90, 0.03);
        assert!((avg - 0.85857).abs() < 0.001);
        assert!(drifted);
    }
}
