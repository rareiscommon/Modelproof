use reqwest::Client;
use serde::{Deserialize, Serialize};
use serde_json::json;
use std::{env, fs, process};

#[derive(Debug, Deserialize, Serialize, Clone)]
pub struct FewShotExample {
    pub input: String,
    pub output: serde_json::Value,
}

#[derive(Debug, Deserialize, Serialize, Clone)]
pub struct PromptConfig {
    pub version_id: String,
    pub system_prompt: String,
    #[serde(default)]
    pub few_shot_examples: Vec<FewShotExample>,
    #[serde(default = "default_model")]
    pub model_name: String,
    #[serde(default = "default_temp")]
    pub temperature: f64,
    #[serde(default = "default_domain")]
    pub domain: String,
}

fn default_model() -> String { "openai/gpt-oss-120b".into() }
fn default_temp() -> f64 { 0.1 }
fn default_domain() -> String { "support".into() }

#[derive(Debug, Deserialize, Serialize, Clone)]
pub struct GoldenCase {
    pub id: String,
    pub text: String,
    pub category: String,
    #[serde(default)]
    pub summary: String,
    #[serde(default)]
    pub difficulty: Option<String>,
}

#[derive(Debug, Deserialize, Serialize, Clone)]
pub struct ModelPrediction {
    pub category: String,
    pub summary: String,
    #[serde(default)]
    pub cited_articles: Vec<String>,
}

#[derive(Debug, Deserialize, Serialize, Clone)]
pub struct CaseResult {
    pub id: String,
    pub expected: String,
    pub got: String,
    pub r#match: bool,
    pub summary: String,
}

#[derive(Debug, Deserialize, Serialize, Clone)]
pub struct EvalRun {
    pub total_cases: usize,
    pub correct: usize,
    pub accuracy: f64,
    #[serde(default)]
    pub results: Vec<CaseResult>,
}

#[derive(Debug, Serialize, PartialEq, Clone)]
pub struct DiffSummary {
    pub baseline_accuracy: f64,
    pub current_accuracy: f64,
    pub delta: f64,
    pub status: String,
    pub regressions: Vec<String>,
    pub improvements: Vec<String>,
}

pub fn load_prompt_yaml(path: &str) -> Result<PromptConfig, String> {
    let raw = fs::read_to_string(path).map_err(|e| format!("read yaml: {e}"))?;
    noyalib::compat::serde_yaml::from_str(&raw).map_err(|e| format!("parse yaml: {e}"))
}

pub fn load_golden_dataset(path: &str) -> Result<Vec<GoldenCase>, String> {
    let raw = fs::read_to_string(path).map_err(|e| format!("read dataset: {e}"))?;
    serde_json::from_str(&raw).map_err(|e| format!("parse dataset: {e}"))
}

pub fn build_groq_messages(cfg: &PromptConfig, input_text: &str) -> Vec<serde_json::Value> {
    let mut msgs = vec![json!({"role": "system", "content": cfg.system_prompt})];
    for ex in &cfg.few_shot_examples {
        msgs.push(json!({"role": "user", "content": ex.input}));
        msgs.push(json!({"role": "assistant", "content": ex.output.to_string()}));
    }
    msgs.push(json!({"role": "user", "content": input_text}));
    msgs
}

pub async fn classify_with_groq(
    client: &Client,
    base_url: &str,
    api_key: &str,
    cfg: &PromptConfig,
    input_text: &str,
) -> Result<ModelPrediction, String> {
    let url = format!("{}/chat/completions", base_url.trim_end_matches('/'));
    let body = json!({
        "model": cfg.model_name,
        "messages": build_groq_messages(cfg, input_text),
        "temperature": cfg.temperature,
        "response_format": { "type": "json_object" }
    });

    let resp = client
        .post(&url)
        .bearer_auth(api_key)
        .json(&body)
        .send()
        .await
        .map_err(|e| format!("http error: {e}"))?;

    if !resp.status().is_success() {
        return Err(format!("Groq API status {}", resp.status()));
    }

    let payload: serde_json::Value = resp.json().await.map_err(|e| format!("json error: {e}"))?;
    let content = payload
        .get("choices")
        .and_then(|c| c.get(0))
        .and_then(|c| c.get("message"))
        .and_then(|m| m.get("content"))
        .and_then(|v| v.as_str())
        .ok_or_else(|| "missing choices.message.content".to_string())?;

    serde_json::from_str::<ModelPrediction>(content).map_err(|e| format!("parse prediction: {e}"))
}

pub fn apply_thresholds(delta: f64, warn: f64, crit: f64) -> &'static str {
    if delta < crit { "CRITICAL" } else if delta < warn { "WARNING" } else { "PASS" }
}

pub fn compare_runs(current: &EvalRun, baseline: &EvalRun, warn: f64, crit: f64) -> DiffSummary {
    let mut regressions = Vec::new();
    let mut improvements = Vec::new();
    for cur in &current.results {
        if let Some(base) = baseline.results.iter().find(|b| b.id == cur.id) {
            if base.r#match && !cur.r#match { regressions.push(cur.id.clone()); }
            else if !base.r#match && cur.r#match { improvements.push(cur.id.clone()); }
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

pub fn render_html_report(run: &EvalRun, diff: Option<&DiffSummary>) -> String {
    let badge = diff.map(|d| d.status.as_str()).unwrap_or("BASELINE");
    let delta_line = diff
        .map(|d| format!("Baseline: {:.1}% | Current: {:.1}% | Delta: {:+.1} pp", d.baseline_accuracy * 100.0, d.current_accuracy * 100.0, d.delta * 100.0))
        .unwrap_or_else(|| format!("Accuracy: {:.1}% ({}/{})", run.accuracy * 100.0, run.correct, run.total_cases));

    let mut rows = String::new();
    for r in &run.results {
        let icon = if r.r#match { "PASS" } else { "FAIL" };
        rows.push_str(&format!(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>\n",
            r.id, r.expected, r.got, icon, r.summary
        ));
    }

    format!(
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\"><title>Modelproof Report</title></head><body><h1>Modelproof Evaluation Report [{}]</h1><p>{}</p><table border=\"1\" cellpadding=\"6\"><thead><tr><th>ID</th><th>Expected</th><th>Got</th><th>Status</th><th>Summary</th></tr></thead><tbody>{}</tbody></table></body></html>",
        badge, delta_line, rows
    )
}

pub async fn send_slack_alert(client: &Client, webhook_url: &str, diff: &DiffSummary) -> Result<(), String> {
    let color = match diff.status.as_str() {
        "CRITICAL" => "#d93025",
        "WARNING" => "#f9ab00",
        _ => "#188038",
    };
    let payload = json!({
        "attachments": [{
            "color": color,
            "title": format!("Modelproof Gate: {}", diff.status),
            "text": format!(
                "Baseline: {:.1}% | Current: {:.1}% | Delta: {:+.1} pp | Regressions: {}",
                diff.baseline_accuracy * 100.0,
                diff.current_accuracy * 100.0,
                diff.delta * 100.0,
                diff.regressions.len()
            )
        }]
    });

    let resp = client
        .post(webhook_url)
        .json(&payload)
        .send()
        .await
        .map_err(|e| format!("slack http error: {e}"))?;

    if !resp.status().is_success() {
        return Err(format!("Slack webhook returned {}", resp.status()));
    }
    Ok(())
}

#[tokio::main]
async fn main() {
    let args: Vec<String> = env::args().collect();
    match args.get(1).map(String::as_str) {
        Some("eval") if args.len() == 4 => {
            let cfg = load_prompt_yaml(args.get(2).unwrap()).expect("load prompt yaml");
            let cases = load_golden_dataset(args.get(3).unwrap()).expect("load dataset");
            let api_key = env::var("GROQ_API_KEY").expect("GROQ_API_KEY required");
            let base_url = env::var("GROQ_BASE_URL").unwrap_or_else(|_| "https://groq.com".into());
            let client = Client::new();
            let mut results = Vec::with_capacity(cases.len());
            for case in &cases {
                let pred = classify_with_groq(&client, &base_url, &api_key, &cfg, &case.text).await.expect("classification failed");
                let matched = pred.category == case.category;
                results.push(CaseResult { id: case.id.clone(), expected: case.category.clone(), got: pred.category, r#match: matched, summary: pred.summary });
            }
            let correct = results.iter().filter(|r| r.r#match).count();
            let run = EvalRun { total_cases: results.len(), correct, accuracy: if results.is_empty() { 0.0 } else { correct as f64 / results.len() as f64 }, results };
            println!("{}", serde_json::to_string_pretty(&run).unwrap());
        }
        Some("diff") if args.len() == 4 => {
            let cur: EvalRun = serde_json::from_str(&fs::read_to_string(args.get(2).unwrap()).expect("read cur")).expect("parse cur");
            let base: EvalRun = serde_json::from_str(&fs::read_to_string(args.get(3).unwrap()).expect("read base")).expect("parse base");
            let diff = compare_runs(&cur, &base, -0.03, -0.08);
            println!("{}", serde_json::to_string_pretty(&diff).unwrap());
            if diff.status == "CRITICAL" { process::exit(1); }
        }
        Some("report") if args.len() >= 4 => {
            let cur: EvalRun = serde_json::from_str(&fs::read_to_string(args.get(2).unwrap()).expect("read cur")).expect("parse cur");
            let out_path = args.get(3).unwrap();
            let diff = args.get(4).map(|b_path| {
                let base: EvalRun = serde_json::from_str(&fs::read_to_string(b_path).expect("read base")).expect("parse base");
                compare_runs(&cur, &base, -0.03, -0.08)
            });
            fs::write(out_path, render_html_report(&cur, diff.as_ref())).expect("write html report");
            println!("Wrote HTML report to {out_path}");
        }
        Some("alert") if args.len() == 4 => {
            let cur: EvalRun = serde_json::from_str(&fs::read_to_string(args.get(2).unwrap()).expect("read cur")).expect("parse cur");
            let base: EvalRun = serde_json::from_str(&fs::read_to_string(args.get(3).unwrap()).expect("read base")).expect("parse base");
            let webhook = env::var("SLACK_WEBHOOK_URL").expect("SLACK_WEBHOOK_URL required");
            let diff = compare_runs(&cur, &base, -0.03, -0.08);
            send_slack_alert(&Client::new(), &webhook, &diff).await.expect("send slack alert");
            println!("Sent Slack alert ({})", diff.status);
        }
        _ => {
            eprintln!("Usage:\n  modelproof-cli eval <prompt.yaml> <dataset.json>\n  modelproof-cli diff <current.json> <baseline.json>\n  modelproof-cli report <current.json> <out.html> [baseline.json]\n  modelproof-cli alert <current.json> <baseline.json>");
            process::exit(2);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    use tokio::net::TcpListener;

    #[test]
    fn test_html_report_generation() {
        let run = EvalRun {
            total_cases: 1,
            correct: 1,
            accuracy: 1.0,
            results: vec![CaseResult {
                id: "grc-0001".into(),
                expected: "prohibited".into(),
                got: "prohibited".into(),
                r#match: true,
                summary: "Social scoring prohibited.".into(),
            }],
        };
        let diff = DiffSummary {
            baseline_accuracy: 0.90,
            current_accuracy: 1.0,
            delta: 0.10,
            status: "PASS".into(),
            regressions: vec![],
            improvements: vec!["grc-0001".into()],
        };
        let html = render_html_report(&run, Some(&diff));
        assert!(html.contains("Modelproof Evaluation Report [PASS]"));
        assert!(html.contains("grc-0001"));
    }

    #[tokio::test]
    async fn test_slack_webhook_alerter_against_mock_server() {
        let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
        let addr = listener.local_addr().unwrap();
        tokio::spawn(async move {
            let (mut socket, _) = listener.accept().await.unwrap();
            let mut buf = [0u8; 4096];
            let n = socket.read(&mut buf).await.unwrap();
            let req_str = String::from_utf8_lossy(&buf[..n]);
            assert!(req_str.contains("Modelproof Gate: CRITICAL"));
            socket.write_all(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok").await.unwrap();
        });

        let diff = DiffSummary {
            baseline_accuracy: 0.90,
            current_accuracy: 0.75,
            delta: -0.15,
            status: "CRITICAL".into(),
            regressions: vec!["grc-0002".into()],
            improvements: vec![],
        };
        send_slack_alert(&Client::new(), &format!("http://{addr}"), &diff).await.expect("slack alert");
    }
}
