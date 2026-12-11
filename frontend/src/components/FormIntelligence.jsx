import { useState } from "react";
import {
  ClipboardList,
  UploadCloud,
  CheckCircle2,
  AlertTriangle,
  Database,
  Clock,
  Download,
  FileJson,
  ShieldCheck
} from "lucide-react";

import { api } from "../services/api";
import "./FormIntelligence.css";

function Status({ value }) {
  const positive = ["success", "consistent", "valid"];
  const negative = ["invalid", "inconsistent", "error"];

  const color = positive.includes(value)
    ? "green"
    : negative.includes(value)
    ? "red"
    : "amber";

  return (
    <span className={`fi-status ${color}`}>
      {String(value || "unknown").replaceAll("_", " ")}
    </span>
  );
}

function Metric({ label, value, icon: Icon }) {
  return (
    <div className="fi-metric">
      <Icon size={20} />
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function Panel({ title, children }) {
  return (
    <section className="fi-panel">
      <h3>{title}</h3>
      {children}
    </section>
  );
}

function JsonView({ data }) {
  return (
    <pre className="fi-json">
      {JSON.stringify(data, null, 2)}
    </pre>
  );
}

export default function FormIntelligence() {
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [synthetic, setSynthetic] = useState(false);

  function chooseFile(selected) {
    if (!selected) return;

    setResult(null);
    setError("");
    setFile(null);
    setSynthetic(false);

    if (!selected.name.toLowerCase().endsWith(".json")) {
      setError("Please select a JSON file.");
      return;
    }

    if (selected.size > 15 * 1024 * 1024) {
      setError("Maximum file size: 15 MB.");
      return;
    }

    setFile(selected);
  }

  async function loadDemo() {
    setBusy(true);
    setError("");
    setResult(null);

    try {
      const data = await api.claim("CLM-SYN-001");

      const demoFile = new File(
        [JSON.stringify(data.claim, null, 2)],
        "CLM-SYN-001.json",
        { type: "application/json" }
      );

      setFile(demoFile);
      setSynthetic(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function analyze() {
    if (!file) return;

    setBusy(true);
    setError("");
    setResult(null);

    try {
      const response = await api.form(file, synthetic);
      setResult(response);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function exportResult() {
    if (!result) return;

    const blob = new Blob(
      [JSON.stringify(result, null, 2)],
      { type: "application/json" }
    );

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = `${result.claim_id || "claim"}-form-result.json`;
    link.click();

    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const normalized = result?.normalized_claim || {};
  const validation = result?.validation || {};
  const evidences = result?.evidences || [];

  const diagnostics = [
    ...(validation.warnings || []),
    ...(validation.contradictions || []),
    ...(validation.normalization_issues || []),
    ...(result?.errors || [])
  ];

  return (
    <div className="form-intelligence">

      <header className="fi-header">
        <div className="fi-header-icon">
          <ClipboardList size={30} />
        </div>
        <div>
          <h1>Form Intelligence</h1>
          <p>
            Claim normalization, validation and
            structured evidence extraction.
          </p>
        </div>
      </header>

      <Panel title="Claim form analysis">
        <label
          className="fi-upload"
          onDragOver={(event) => event.preventDefault()}
          onDrop={(event) => {
            event.preventDefault();
            if (!busy) chooseFile(event.dataTransfer.files[0]);
          }}
        >
          <UploadCloud size={36} />

          <strong>
            {file ? file.name : "Upload a claim JSON file"}
          </strong>

          <span>Drag and drop or click to browse</span>

          <input
            type="file"
            accept=".json,application/json"
            disabled={busy}
            onChange={(event) => {
              chooseFile(event.target.files[0]);
              event.target.value = "";
            }}
          />
        </label>

        <label className="fi-checkbox">
          <input
            type="checkbox"
            checked={synthetic}
            disabled={busy}
            onChange={(event) =>
              setSynthetic(event.target.checked)
            }
          />
          User-declared synthetic benchmark data
        </label>

        <div className="fi-actions">
          <button
            className="fi-primary"
            onClick={analyze}
            disabled={!file || busy}
          >
            <ShieldCheck size={17} />
            {busy ? "Processing..." : "Analyze form"}
          </button>

          <button
            className="fi-secondary"
            onClick={loadDemo}
            disabled={busy}
          >
            <FileJson size={17} />
            Load demo claim
          </button>

          <button
            className="fi-secondary"
            onClick={exportResult}
            disabled={!result || busy}
          >
            <Download size={17} />
            Export JSON
          </button>
        </div>

        <p className="fi-note">
          Standalone analysis. No permanent claim is created
          and no attachment is analyzed in this module.
        </p>

        {error && (
          <div className="fi-error">
            <AlertTriangle size={18} />
            {error}
          </div>
        )}
      </Panel>

      {result && (
        <>
          <div className="fi-metrics">
            <Metric
              label="Validation status"
              value={<Status value={result.status} />}
              icon={CheckCircle2}
            />

            <Metric
              label="Extracted evidence"
              value={evidences.length}
              icon={Database}
            />

            <Metric
              label="Consistency"
              value={
                <Status value={result.consistency?.status} />
              }
              icon={ShieldCheck}
            />

            <Metric
              label="Agent latency"
              value={
                `${(result.processing_time_seconds * 1000)
                  .toFixed(2)} ms`
              }
              icon={Clock}
            />
          </div>

          <div className="fi-columns">
            <Panel title="Claim summary">
              <div className="fi-field">
                <span>Claim ID</span>
                <strong>{result.claim_id || "Unknown"}</strong>
              </div>

              <div className="fi-field">
                <span>Policy ID</span>
                <strong>{normalized.policy_id || "Unknown"}</strong>
              </div>

              <div className="fi-field">
                <span>Domain</span>
                <strong>
                  {result.domain || "Unknown"}
                  {result.domain_inferred ? " (inferred)" : ""}
                </strong>
              </div>

              <div className="fi-field">
                <span>Identifier validation</span>
                <Status
                  value={result.identity_valid ? "valid" : "invalid"}
                />
              </div>

              <div className="fi-field">
                <span>Incident date</span>
                <strong>
                  {normalized.incident_date || "Missing"}
                </strong>
              </div>

              <div className="fi-field">
                <span>Incident type</span>
                <strong>
                  {normalized.incident_type || "Missing"}
                </strong>
              </div>

              <div className="fi-field">
                <span>Declared amount</span>
                <strong>
                  {normalized.estimated_amount_eur != null
                    ? `${normalized.estimated_amount_eur} EUR`
                    : "Missing"}
                </strong>
              </div>
            </Panel>

            <Panel title="Validation diagnostics">
              <div className="fi-field">
                <span>Missing fields</span>
                <strong>
                  {(validation.missing_fields || []).length}
                </strong>
              </div>

              <div className="fi-field">
                <span>Invalid fields</span>
                <strong>
                  {Object.keys(validation.invalid_fields || {}).length}
                </strong>
              </div>

              <div className="fi-field">
                <span>Warnings</span>
                <strong>
                  {(validation.warnings || []).length}
                </strong>
              </div>

              <div className="fi-field">
                <span>Contradictions</span>
                <strong>
                  {(validation.contradictions || []).length}
                </strong>
              </div>

              {result.status === "success" &&
                diagnostics.length === 0 && (
                  <div className="fi-success">
                    <CheckCircle2 size={18} />
                    No validation issues detected.
                  </div>
                )}

              {(validation.missing_fields || []).map((field, i) => (
                <div className="fi-warning" key={`missing-${i}`}>
                  Missing: {field}
                </div>
              ))}

              {Object.entries(validation.invalid_fields || {})
                .map(([field, reason]) => (
                  <div className="fi-warning" key={field}>
                    {field}: {JSON.stringify(reason)}
                  </div>
                ))}

              {diagnostics.map((item, i) => (
                <div className="fi-warning" key={`diag-${i}`}>
                  {typeof item === "string"
                    ? item
                    : JSON.stringify(item)}
                </div>
              ))}

              {(result.consistency?.issues || []).map((item, i) => (
                <div className="fi-warning" key={`consistency-${i}`}>
                  {typeof item === "string"
                    ? item
                    : JSON.stringify(item)}
                </div>
              ))}
            </Panel>
          </div>

          <Panel title={`Extracted evidence (${evidences.length})`}>
            <p className="fi-note">
              Extraction confidence does not establish
              the truth of a declared fact.
            </p>

            <div className="fi-evidence-grid">
              {evidences.map((evidence) => (
                <article
                  className="fi-evidence"
                  key={evidence.evidence_id}
                >
                  <div className="fi-evidence-top">
                    <CheckCircle2 size={18} />
                    <Status
                      value={evidence.attributes?.verification_status}
                    />
                  </div>

                  <h4>{evidence.claim}</h4>

                  <small>{evidence.evidence_id}</small>

                  <div className="fi-field">
                    <span>Extraction confidence</span>
                    <strong>
                      {(evidence.confidence * 100).toFixed(1)}%
                    </strong>
                  </div>

                  <div className="fi-source">
                    {evidence.source_ref}
                  </div>

                  <details>
                    <summary>Evidence attributes</summary>
                    <JsonView data={evidence.attributes} />
                  </details>
                </article>
              ))}
            </div>
          </Panel>

          <div className="fi-columns">
            <Panel title="Normalized claim JSON">
              <JsonView data={normalized} />
            </Panel>

            <Panel title="Source provenance">
              <JsonView data={result.provenance || {}} />
            </Panel>
          </div>
        </>
      )}
    </div>
  );
}
