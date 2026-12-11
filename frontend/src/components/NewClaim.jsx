import { useEffect, useRef, useState } from "react";
import {
  ShieldCheck, FilePlus, Camera, FileText,
  UploadCloud, X, Save, Play, CheckCircle2,
  AlertTriangle, Loader2, ArrowRight
} from "lucide-react";

import { api } from "../services/api";
import "./NewClaim.css";

const INCIDENT_TYPES = [
  ["collision", "Collision"],
  ["mechanical_failure", "Mechanical failure"],
  ["theft", "Theft"],
  ["glass_breakage", "Glass breakage"],
  ["fire", "Fire"],
  ["vandalism", "Vandalism"],
  ["natural_disaster", "Natural disaster"],
  ["other", "Other"]
];

const MAX_FILE_SIZE = 15 * 1024 * 1024;
const MAX_TOTAL_SIZE = 50 * 1024 * 1024;

function localDate() {
  const d = new Date();
  return [
    d.getFullYear(),
    String(d.getMonth() + 1).padStart(2, "0"),
    String(d.getDate()).padStart(2, "0")
  ].join("-");
}

function FileUpload({
  title, description, accept, files,
  onAdd, onRemove, icon: Icon, disabled
}) {
  const input = useRef(null);

  return (
    <div className="nc-upload-group">
      <button
        type="button"
        className="nc-upload"
        disabled={disabled}
        onClick={() => input.current?.click()}
      >
        <Icon size={30}/>
        <strong>{title}</strong>
        <span>{description}</span>
        <span className="nc-upload-action">
          <UploadCloud size={15}/> Browse files
        </span>
      </button>

      <input
        ref={input}
        type="file"
        accept={accept}
        multiple
        hidden
        disabled={disabled}
        onChange={e => {
          onAdd(Array.from(e.target.files || []));
          e.target.value = "";
        }}
      />

      {files.map((file, index) => (
        <div className="nc-file" key={`${file.name}-${index}`}>
          <Icon size={17}/>
          <div>
            <strong>{file.name}</strong>
            <small>
              {(file.size / 1024 / 1024).toFixed(2)} MB
            </small>
          </div>
          <button
            type="button"
            disabled={disabled}
            aria-label={`Remove ${file.name}`}
            onClick={() => onRemove(index)}
          >
            <X size={16}/>
          </button>
        </div>
      ))}
    </div>
  );
}

export default function NewClaim({ onCreated, onOpen }) {
  const [policies, setPolicies] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [created, setCreated] = useState(null);
  const [analysis, setAnalysis] = useState(null);

  const [images, setImages] = useState([]);
  const [documents, setDocuments] = useState([]);

  const [form, setForm] = useState({
    policy_id: "",
    incident_type: "collision",
    incident_date: localDate(),
    estimated_amount_eur: "",
    location: "",
    description: ""
  });

  useEffect(() => {
    let active = true;

    api.policies()
      .then(data => {
        if (!active) return;

        setPolicies(data);

        setForm(previous => ({
          ...previous,
          policy_id: data[0]?.policy_id || ""
        }));
      })
      .catch(e => {
        if (active) setError(e.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => { active = false; };
  }, []);

  const policy = policies.find(
    p => p.policy_id === form.policy_id
  );

  const locked = Boolean(busy || created);

  function update(name, value) {
    setForm(previous => ({
      ...previous,
      [name]: value
    }));
  }

  function addFiles(incoming, category) {
    setError("");

    const current = category === "images"
      ? images : documents;

    const allowed = category === "images"
      ? /\.(jpg|jpeg|png|webp)$/i
      : /\.pdf$/i;

    const limit = category === "images" ? 10 : 5;

    if (incoming.some(f => !allowed.test(f.name))) {
      setError("Unsupported file format.");
      return;
    }

    if (incoming.some(f => !f.size || f.size > MAX_FILE_SIZE)) {
      setError("Each file must be non-empty and below 15 MB.");
      return;
    }

    const next = [...current];

    for (const file of incoming) {
      const duplicate = next.some(f =>
        f.name === file.name &&
        f.size === file.size &&
        f.lastModified === file.lastModified
      );

      if (!duplicate) next.push(file);
    }

    if (next.length > limit) {
      setError(`Maximum ${limit} files for this category.`);
      return;
    }

    const combined = category === "images"
      ? [...next, ...documents]
      : [...images, ...next];

    if (combined.reduce((sum, f) => sum + f.size, 0)
        > MAX_TOTAL_SIZE) {
      setError("Total attachment size must not exceed 50 MB.");
      return;
    }

    if (category === "images") setImages(next);
    else setDocuments(next);
  }

  async function submit(event) {
    event.preventDefault();

    if (busy || created) return;

    const analyze =
      event.nativeEvent.submitter?.value === "analyze";

    setError("");

    if (!form.description.trim()) {
      setError("Please provide an incident description.");
      return;
    }

    setBusy("Creating claim...");

    try {
      const data = new FormData();

      Object.entries(form).forEach(([key, value]) => {
        data.append(key, value);
      });

      images.forEach(file => data.append("images", file));
      documents.forEach(file => data.append("documents", file));

      const response = await api.createClaim(data);

      setCreated(response);

      await onCreated?.(response.claim_id);

      if (analyze) {
        setBusy("Running multi-agent analysis...");

        const result = await api.analyze(response.claim_id);

        setAnalysis(result);

        await onCreated?.(response.claim_id);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  async function retryAnalysis() {
    if (!created || busy) return;

    setBusy("Running multi-agent analysis...");
    setError("");

    try {
      const result = await api.analyze(created.claim_id);

      setAnalysis(result);

      await onCreated?.(created.claim_id);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  function reset() {
    setCreated(null);
    setAnalysis(null);
    setError("");
    setImages([]);
    setDocuments([]);

    setForm({
      policy_id: policies[0]?.policy_id || "",
      incident_type: "collision",
      incident_date: localDate(),
      estimated_amount_eur: "",
      location: "",
      description: ""
    });
  }

  return (
    <div className="nc-page">
      <div className="nc-heading">
        <div className="nc-heading-icon">
          <FilePlus size={30}/>
        </div>
        <div>
          <h2>Create New Claim</h2>
          <p>Register an insurance claim and submit supporting evidence.</p>
        </div>
      </div>

      <div className="nc-notice">
        <ShieldCheck size={21}/>
        <div>
          <strong>Research demonstration</strong>
          <p>
            Policies are synthetic. Uploaded evidence is analyzed
            for demonstration purposes. No real payment is issued.
          </p>
        </div>
      </div>

      {error && (
        <div className="nc-error" role="alert">
          <AlertTriangle size={20}/>
          {error}
        </div>
      )}

      {created && (
        <section className="nc-success">
          <CheckCircle2 size={30}/>
          <div>
            <h3>Claim successfully registered</h3>
            <code>{created.claim_id}</code>
            <p>
              Form validation: {
                created.form_validation?.replaceAll("_", " ")
              }
            </p>

            {analysis ? (
              <div className="nc-result-grid">
                <div>
                  <span>Decision</span>
                  <strong>
                    {analysis.decision.coverage_decision.replaceAll("_", " ")}
                  </strong>
                </div>
                <div>
                  <span>Review route</span>
                  <strong>
                    {analysis.decision.route.replaceAll("_", " ")}
                  </strong>
                </div>
                <div>
                  <span>Fraud score</span>
                  <strong>
                    {(analysis.decision.fraud_score * 100).toFixed(0)}%
                  </strong>
                </div>
                <div>
                  <span>Assessment coverage</span>
                  <strong>
                    {(analysis.decision.assessment_coverage * 100).toFixed(0)}%
                  </strong>
                </div>
              </div>
            ) : (
              <p>Analysis not yet completed.</p>
            )}

            <div className="nc-actions">
              {!analysis && (
                <button
                  type="button"
                  className="nc-primary"
                  disabled={Boolean(busy)}
                  onClick={retryAnalysis}
                >
                  <Play size={16}/> Analyze claim
                </button>
              )}

              <button
                type="button"
                className="nc-primary"
                disabled={Boolean(busy)}
                onClick={() => onOpen?.(created.claim_id)}
              >
                View claim <ArrowRight size={16}/>
              </button>

              <button
                type="button"
                className="nc-secondary"
                disabled={Boolean(busy)}
                onClick={reset}
              >
                Create another
              </button>
            </div>
          </div>
        </section>
      )}

      <form onSubmit={submit}>
        <section className="nc-panel">
          <div className="nc-section-title">
            <ShieldCheck size={22}/>
            <div>
              <h3>01 — Policy Information</h3>
              <p>Select the applicable insurance contract.</p>
            </div>
          </div>

          <label className="nc-field">
            Insurance policy *
            <select
              required
              disabled={locked || loading}
              value={form.policy_id}
              onChange={e => update("policy_id", e.target.value)}
            >
              <option value="">
                {loading ? "Loading policies..." : "Select a policy"}
              </option>

              {policies.map(p => (
                <option key={p.policy_id} value={p.policy_id}>
                  {p.policy_id} — {p.product}
                </option>
              ))}
            </select>
          </label>

          {policy && (
            <div className="nc-policy">
              <div>
                <span>Product</span>
                <strong>{policy.product}</strong>
              </div>
              <div>
                <span>Deductible</span>
                <strong>€{policy.deductible_eur}</strong>
              </div>
              <div>
                <span>Effective from</span>
                <strong>{policy.effective_from}</strong>
              </div>
              <div>
                <span>Effective to</span>
                <strong>{policy.effective_to}</strong>
              </div>
              <div className="nc-coverage">
                <span>Coverage</span>
                <div className="nc-tags">
                  {policy.coverage.map(c => (
                    <span key={c}>{c.replaceAll("_", " ")}</span>
                  ))}
                </div>
              </div>
            </div>
          )}
        </section>

        <section className="nc-panel">
          <div className="nc-section-title">
            <FileText size={22}/>
            <div>
              <h3>02 — Incident Details</h3>
              <p>Provide accurate information about the incident.</p>
            </div>
          </div>

          <div className="nc-grid">
            <label className="nc-field">
              Incident type *
              <select
                disabled={locked}
                value={form.incident_type}
                onChange={e => update("incident_type", e.target.value)}
              >
                {INCIDENT_TYPES.map(([value, label]) => (
                  <option key={value} value={value}>{label}</option>
                ))}
              </select>
            </label>

            <label className="nc-field">
              Incident date *
              <input
                required
                type="date"
                max={localDate()}
                disabled={locked}
                value={form.incident_date}
                onChange={e => update("incident_date", e.target.value)}
              />
            </label>

            <label className="nc-field">
              Estimated amount (EUR) *
              <input
                required
                type="number"
                min="0"
                max="100000000"
                step="0.01"
                placeholder="2500.00"
                disabled={locked}
                value={form.estimated_amount_eur}
                onChange={e => update("estimated_amount_eur", e.target.value)}
              />
            </label>

            <label className="nc-field">
              Incident location
              <input
                maxLength={200}
                placeholder="City or location"
                disabled={locked}
                value={form.location}
                onChange={e => update("location", e.target.value)}
              />
            </label>
          </div>

          <label className="nc-field">
            Incident description *
            <textarea
              required
              rows={5}
              maxLength={5000}
              placeholder="Describe the circumstances and observed damage..."
              disabled={locked}
              value={form.description}
              onChange={e => update("description", e.target.value)}
            />
            <small className="nc-counter">
              {form.description.length}/5000
            </small>
          </label>
        </section>

        <section className="nc-panel">
          <div className="nc-section-title">
            <UploadCloud size={22}/>
            <div>
              <h3>03 — Supporting Evidence</h3>
              <p>Attach photos and documents for AI-assisted analysis.</p>
            </div>
          </div>

          <div className="nc-grid">
            <FileUpload
              title="Vehicle Photos"
              description="JPG, PNG, WEBP · Up to 10 files"
              accept=".jpg,.jpeg,.png,.webp"
              files={images}
              icon={Camera}
              disabled={locked}
              onAdd={files => addFiles(files, "images")}
              onRemove={index => setImages(
                previous => previous.filter((_, i) => i !== index)
              )}
            />

            <FileUpload
              title="Supporting Documents"
              description="Single-page PDF · Up to 5 files"
              accept=".pdf"
              files={documents}
              icon={FileText}
              disabled={locked}
              onAdd={files => addFiles(files, "documents")}
              onRemove={index => setDocuments(
                previous => previous.filter((_, i) => i !== index)
              )}
            />
          </div>

          <div className="nc-attachment-info">
            {images.length} photos · {documents.length} documents
            <span>
              {([...images, ...documents].reduce(
                (sum, f) => sum + f.size, 0
              ) / 1024 / 1024).toFixed(2)} / 50 MB
            </span>
          </div>

          {!images.length && !documents.length && (
            <div className="nc-warning">
              <AlertTriangle size={18}/>
              No supporting evidence attached. Human review may be required.
            </div>
          )}
        </section>

        {busy && (
          <div className="nc-progress" role="status">
            <Loader2 size={21} className="nc-spin"/>
            {busy}
          </div>
        )}

        {!created && (
          <div className="nc-actions nc-submit">
            <button
              type="submit"
              value="save"
              className="nc-secondary"
              disabled={locked || loading || !policies.length}
            >
              <Save size={18}/> Save Claim
            </button>

            <button
              type="submit"
              value="analyze"
              className="nc-primary"
              disabled={locked || loading || !policies.length}
            >
              <Play size={18}/> Create & Analyze
            </button>
          </div>
        )}
      </form>
    </div>
  );
}
