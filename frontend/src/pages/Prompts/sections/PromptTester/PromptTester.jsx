import { FlaskConical } from "lucide-react";
import { useState } from "react";
import Button from "../../../../components/Button/Button";
import Card from "../../../../components/Card/Card";
import StatusBadge from "../../../../components/StatusBadge/StatusBadge";
import { useApi } from "../../../../hooks/useApi";
import { aiApi, jobsApi } from "../../../../services/endpoints";
import { toast } from "../../../../stores/toastStore";
import "./PromptTester.css";

const SAMPLES = {
  language: "Arabic Egyptian",
  image_count: 6,
  analysis: { subject: "Luxury watch on marble", style: "minimal", colors: ["gold", "white"], tone: "premium" },
  caption: "A timeless piece for every moment.",
  current_hook: "Time never looked this good",
  tracks: "1. Golden Hour (Luxury)\n2. City Lights (Trending)",
};

function sampleVariables(prompt) {
  const names = [...new Set([...prompt.matchAll(/\{\{\s*(\w+)\s*\}\}/g)].map((m) => m[1]))];
  return JSON.stringify(Object.fromEntries(names.map((n) => [n, SAMPLES[n] ?? ""])), null, 2);
}

export default function PromptTester({ prompt }) {
  const { data: jobs } = useApi(() => jobsApi.list({ page_size: 30 }), []);
  const [variables, setVariables] = useState(() => sampleVariables(prompt.prompt));
  const [jobId, setJobId] = useState("");
  const [includeImages, setIncludeImages] = useState(false);
  const [result, setResult] = useState(null);
  const [pending, setPending] = useState(false);

  async function run() {
    let parsed;
    try {
      parsed = variables.trim() ? JSON.parse(variables) : {};
    } catch {
      toast.error("Variables must be valid JSON");
      return;
    }
    setPending(true);
    setResult(null);
    try {
      setResult(await aiApi.testPrompt({ prompt: prompt.prompt, variables: parsed, job_id: jobId || null, include_images: includeImages && Boolean(jobId) }));
    } catch (err) {
      setResult({ error: err.message });
    } finally {
      setPending(false);
    }
  }

  return (
    <Card title="Test prompt" subtitle="Runs the saved prompt text against Gemini once (no retries). Usage is recorded.">
      <div className="prompt-tester">
        <div className="prompt-tester-inputs">
          <div>
            <label className="label" htmlFor="test-vars">
              Variables (JSON)
            </label>
            <textarea id="test-vars" className="field mono" rows={8} value={variables} onChange={(e) => setVariables(e.target.value)} spellCheck={false} />
          </div>
          <div className="prompt-tester-side">
            <div>
              <label className="label" htmlFor="test-job">
                Use data from job (optional)
              </label>
              <select id="test-job" className="field" value={jobId} onChange={(e) => setJobId(e.target.value)}>
                <option value="">No job</option>
                {(jobs?.items || []).map((j) => (
                  <option key={j.id} value={j.id}>
                    JOB #{j.number} · {j.image_count} images
                  </option>
                ))}
              </select>
            </div>
            <label className="prompt-tester-check">
              <input type="checkbox" checked={includeImages} disabled={!jobId} onChange={(e) => setIncludeImages(e.target.checked)} />
              Send the job's images (up to 6)
            </label>
            <Button variant="primary" icon={FlaskConical} loading={pending} onClick={run}>
              Run test
            </Button>
          </div>
        </div>

        {result?.error && <p className="prompt-tester-error">{result.error}</p>}
        {result && !result.error && (
          <div className="prompt-tester-result">
            <div className="prompt-tester-meta">
              <StatusBadge tone="success">Success</StatusBadge>
              {result.is_mock && <StatusBadge tone="warning">Mock response</StatusBadge>}
              <span className="mono">
                {result.provider} / {result.model}
              </span>
              <span>
                {result.input_tokens} in · {result.output_tokens} out tokens
              </span>
            </div>
            <pre className="mono rtl-auto">{JSON.stringify(result.output, null, 2)}</pre>
            <details>
              <summary>Rendered prompt</summary>
              <pre className="mono">{result.rendered_prompt}</pre>
            </details>
          </div>
        )}
      </div>
    </Card>
  );
}
