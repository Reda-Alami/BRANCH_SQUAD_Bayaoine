import { useState, useEffect, useRef } from "react";
import {
  ShieldCheck, LayoutDashboard, Files, ScanLine,
  FileSearch, Network, BrainCircuit, Activity,
  RefreshCw, UploadCloud, AlertTriangle, CheckCircle2,
  ChevronRight, Search, Play, Clock, Database,
  Download, Cpu, Menu, X, ClipboardList
} from "lucide-react";

import {
  BarChart, Bar, XAxis, YAxis, Tooltip,
  ResponsiveContainer, CartesianGrid,
  PieChart, Pie, Cell
} from "recharts";

import ForceGraph2D from "react-force-graph-2d";
import { api } from "./services/api";
import "./App.css";
import FormIntelligence from "./components/FormIntelligence";
import NewClaim from "./components/NewClaim";
import { FilePlus } from "lucide-react";

const money = (value) =>
  value == null ? "—" :
    new Intl.NumberFormat("fr-FR", {
      style: "currency", currency: "EUR"
    }).format(value);

const percent = (value) =>
  value == null ? "—" : `${(value * 100).toFixed(1)}%`;

const format = (value) =>
  String(value ?? "unknown").replaceAll("_", " ");

const COLORS = ["#38bdf8", "#f59e0b", "#ef4444", "#34d399"];

const navigation = [
  ["dashboard", "Overview", LayoutDashboard],
  ["claims", "Claims Management", Files],
  ["new-claim", "New Claim", FilePlus],
  ["forms", "Form Intelligence", ClipboardList],
  ["vision", "Vision AI Lab", ScanLine],
  ["documents", "Document Intelligence", FileSearch],
  ["graph", "Knowledge Graph", Network],
  ["xai", "Explainable AI", BrainCircuit],
];

function Badge({ value }) {
  const text = String(value ?? "unknown");

  const tone = [
    "healthy", "connected", "covered",
    "automatic", "not_triggered", "success",
    "running", "available", "initialized", "configured"
  ].includes(text) ? "green" :
    ["fraud_review", "high", "triggered",
     "not_covered", "inconsistent"].includes(text)
      ? "red" : "amber";

  return <span className={`badge ${tone}`}>
    {format(text)}
  </span>;
}

function Panel({ title, subtitle, children }) {
  return <section className="panel">
    <div className="panel-heading">
      <h3>{title}</h3>
      {subtitle && <p>{subtitle}</p>}
    </div>
    {children}
  </section>;
}

function Metric({ label, value, icon: Icon, color, note }) {
  return <div className="metric">
    <div className="metric-top">
      <span>{label}</span>
      <div className={`metric-icon ${color}`}>
        <Icon size={20}/>
      </div>
    </div>
    <strong>{value}</strong>
    <small>{note}</small>
  </div>;
}

function Empty({ text }) {
  return <div className="empty">{text}</div>;
}

function ClaimTable({ claims, onSelect }) {
  return <div className="table-wrap">
    <table>
      <thead>
        <tr>
          <th>Claim ID</th>
          <th>Incident</th>
          <th>Amount</th>
          <th>Risk score</th>
          <th>Routing</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        {claims.map(c => (
          <tr key={c.claim_id}
              onClick={() => onSelect(c.claim_id)}
              style={{cursor: "pointer"}}>
            <td className="mono">{c.claim_id}</td>
            <td>{format(c.incident?.type)}</td>
            <td>{money(c.estimated_amount_eur)}</td>
            <td>{c.decision?.fraud_score?.toFixed(2) ?? "—"}</td>
            <td>
              <Badge value={c.decision?.route ?? "pending"}/>
            </td>
            <td><ChevronRight size={16}/></td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>;
}

/* =========================================================
   DASHBOARD
========================================================= */

function Dashboard({ data, health, onSelect }) {
  if (!data) return <Empty text="Loading dashboard..."/>;

  const risks = data.claims.map(c => ({
    name: c.claim_id.replace("CLM-SYN-", ""),
    score: c.decision?.fraud_score ?? null
  }));

  const routes = Object.entries(data.routes).map(
    ([name, value]) => ({
      name: format(name), value
    })
  );

  return <>
    <div className="hero">
      <div>
        <span className="eyebrow">
          INSURANCE INTELLIGENCE PLATFORM
        </span>
        <h2>Every decision. Explained.</h2>
        <p>
          Multi-agent claim analysis, fraud detection
          and transparent insurance reasoning.
        </p>
      </div>
      <ShieldCheck size={85} strokeWidth={1}/>
    </div>

    <div className="metrics">
      <Metric
        label="Total claims"
        value={data.total_claims}
        icon={Files}
        color="blue"
        note={`${data.analyzed_claims} analyzed`}
      />

      <Metric
        label="Fraud alerts"
        value={data.fraud_alerts}
        icon={AlertTriangle}
        color="amber"
        note="Claims with triggered rules"
      />

      <Metric
        label="Evidence records"
        value={data.total_evidences}
        icon={Database}
        color="purple"
        note="Structured evidence"
      />

      <Metric
        label="Average latency"
        value={
          data.average_latency_seconds == null
            ? "—"
            : `${data.average_latency_seconds.toFixed(2)}s`
        }
        icon={Clock}
        color="green"
        note="Recorded processing time"
      />
    </div>

    <div className="two-columns">
      <Panel
        title="Fraud risk analysis"
        subtitle="Rule-based risk scores"
      >
        <ResponsiveContainer width="100%" height={260}>
          <BarChart data={risks}>
            <CartesianGrid
              stroke="#24334a"
              vertical={false}
            />
            <XAxis dataKey="name" stroke="#94a3b8"/>
            <YAxis domain={[0, 1]} stroke="#94a3b8"/>
            <Tooltip
              contentStyle={{
                background:"#142238",
                border:"1px solid #334155"
              }}
            />
            <Bar
              dataKey="score"
              fill="#38bdf8"
              radius={[6,6,0,0]}
            />
          </BarChart>
        </ResponsiveContainer>

        <small className="muted">
          Risk score is not a probability of fraud.
        </small>
      </Panel>

      <Panel
        title="Decision routing"
        subtitle="Distribution of analyzed claims"
      >
        <ResponsiveContainer width="100%" height={220}>
          <PieChart>
            <Pie
              data={routes}
              dataKey="value"
              nameKey="name"
              innerRadius={58}
              outerRadius={88}
              paddingAngle={4}
            >
              {routes.map((r,i) => (
                <Cell
                  key={r.name}
                  fill={COLORS[i%4]}
                />
              ))}
            </Pie>
            <Tooltip
              contentStyle={{
                background:"#142238",
                border:"1px solid #334155"
              }}
            />
          </PieChart>
        </ResponsiveContainer>

        <div className="legend">
          {routes.map((r,i) => (
            <span key={r.name}>
              <i style={{background:COLORS[i%4]}}/>
              {r.name}: {r.value}
            </span>
          ))}
        </div>
      </Panel>
    </div>

    <Panel
      title="Recent claims"
      subtitle="Live records from the analysis engine"
    >
      <ClaimTable
        claims={data.claims}
        onSelect={onSelect}
      />
    </Panel>

    <Panel title="System status">
      <div className="service-grid">
        {Object.entries(health?.services ?? {}).map(
          ([name,value]) => (
            <div className="service" key={name}>
              <Activity size={18}/>
              <span>{format(name)}</span>
              <Badge value={value}/>
            </div>
          )
        )}
      </div>
    </Panel>
  </>;
}

/* =========================================================
   CLAIMS MANAGEMENT
========================================================= */

function Claims({
  claims, selected, setSelected,
  detail, run, busy
}) {
  const [search, setSearch] = useState("");

  const result = detail?.analysis;
  const d = result?.decision;

  return <>
    <Panel
      title="Claims registry"
      subtitle="Select a claim to inspect its analysis"
    >
      <div className="search">
        <Search size={18}/>
        <input
          placeholder="Search claim ID..."
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
      </div>

      <ClaimTable
        claims={claims.filter(c =>
          c.claim_id.toLowerCase()
            .includes(search.toLowerCase())
        )}
        onSelect={setSelected}
      />
    </Panel>

    {detail && <>
      <Panel
        title={selected}
        subtitle="Claim details and final decision"
      >
        <div className="toolbar">
          <Badge value={d?.route ?? "pending"}/>

          <button
            disabled={busy}
            onClick={() => run(selected)}
          >
            <Play size={16}/>
            {busy ? "Analyzing..." : "Run analysis"}
          </button>
        </div>

        <div className="detail-grid">
          <div>
            <small>Policy</small>
            <strong>{detail.claim.policy_id}</strong>
          </div>

          <div>
            <small>Incident date</small>
            <strong>{detail.claim.incident.date}</strong>
          </div>

          <div>
            <small>Declared amount</small>
            <strong>
              {money(detail.claim.estimated_amount_eur)}
            </strong>
          </div>

          <div>
            <small>Incident type</small>
            <strong>
              {format(detail.claim.incident.type)}
            </strong>
          </div>
        </div>

        <p>{detail.claim.incident.description}</p>
      </Panel>

      {d && <>
        <div className="metrics">
          <Metric
            label="Risk score"
            value={d.fraud_score.toFixed(2)}
            icon={ShieldCheck}
            color="amber"
            note={format(d.fraud_risk)}
          />

          <Metric
            label="Assessment coverage"
            value={percent(d.assessment_coverage)}
            icon={Activity}
            color="blue"
            note="Evaluated rule weights"
          />

          <Metric
            label="Proposed payment"
            value={money(d.proposed_payment_eur)}
            icon={Files}
            color="purple"
            note="Conditional amount"
          />

          <Metric
            label="Approved payment"
            value={money(d.approved_payment_eur)}
            icon={CheckCircle2}
            color="green"
            note="Final approved amount"
          />
        </div>

        <Panel title="Decision explanation">
          <Badge value={d.coverage_decision}/>

          <p className="explanation">
            {d.explanation}
          </p>

          <div className="legend">
            {(d.clause_ids ?? []).map(c => (
              <span className="tag" key={c}>{c}</span>
            ))}
          </div>
        </Panel>

        <EvidenceTable
          evidence={result.evidence_store.evidences}
        />
      </>}
    </>}
  </>;
}

function EvidenceTable({ evidence }) {
  return <Panel
    title="Evidence registry"
    subtitle={`${evidence.length} structured records`}
  >
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Evidence ID</th>
            <th>Source</th>
            <th>Extracted fact</th>
            <th>Confidence</th>
          </tr>
        </thead>

        <tbody>
          {evidence.map(e => (
            <tr key={e.evidence_id}>
              <td className="mono">{e.evidence_id}</td>
              <td>
                <span className="tag">{e.source_type}</span>
              </td>
              <td>{e.claim}</td>
              <td>{percent(e.confidence)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  </Panel>;
}

/* =========================================================
   VISION AI LAB
========================================================= */

function Vision() {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!file) return;

    const url = URL.createObjectURL(file);

    setPreview(url);

    return () => URL.revokeObjectURL(url);
  }, [file]);

  function choose(f) {
    if (!f || busy) return;

    setFile(f);
    setResult(null);
    setError("");
  }

  async function analyze() {
    if (!file || busy) return;

    setBusy(true);
    setError("");
    setResult(null);

    try {
      setResult(await api.vision(file));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return <>
    <Panel
      title="Vehicle damage detection"
      subtitle="YOLO11s-seg • Real model inference"
    >
      <label
        className="upload"
        onDragOver={e => e.preventDefault()}
        onDrop={e => {
          e.preventDefault();
          choose(e.dataTransfer.files[0]);
        }}
      >
        <UploadCloud size={42}/>

        <strong>
          {file?.name ?? "Drop a vehicle image here"}
        </strong>

        <span>JPG, PNG, WEBP — maximum 15 MB</span>

        <input
          type="file"
          accept=".jpg,.jpeg,.png,.webp"
          disabled={busy}
          onChange={e => choose(e.target.files[0])}
        />
      </label>

      <button
        disabled={!file || busy}
        onClick={analyze}
      >
        <ScanLine size={18}/>
        {busy ? "Running inference..." : "Analyze damage"}
      </button>

      {error && <div className="error">{error}</div>}
    </Panel>

    {file && <div className="two-columns">
      <Panel title="Original image">
        <img
          className="vehicle-image"
          src={preview}
          alt="Original vehicle"
        />
      </Panel>

      <Panel title="AI detection result">
        {result ? (
          <img
            className="vehicle-image"
            src={result.annotated_image}
            alt="Detected vehicle damage"
          />
        ) : (
          <Empty text="Run the model to visualize detections."/>
        )}
      </Panel>
    </div>}

    {result && <>
      <div className="metrics">
        <Metric
          label="Detected objects"
          value={result.detection_count}
          icon={ScanLine}
          color="blue"
          note="Model predictions"
        />

        <Metric
          label="Processing time"
          value={`${result.processing_time_seconds.toFixed(3)}s`}
          icon={Clock}
          color="green"
          note="API inference"
        />

        <Metric
          label="Model"
          value={result.model}
          icon={Cpu}
          color="purple"
          note="Real inference"
        />
      </div>

      <Panel title="Detected damage">
        {result.detections.length === 0 && (
          <Empty text="No damage detected above the model threshold."/>
        )}

        {result.detections.map(d => (
          <div className="detection" key={d.detection_id}>
            <div className="toolbar">
              <strong>{format(d.damage_type)}</strong>
              <span>{percent(d.confidence)}</span>
            </div>

            <div className="progress">
              <div style={{width:percent(d.confidence)}}/>
            </div>

            <small className="muted">
              Bounding box: {
                d.bounding_box.map(x => x.toFixed(1)).join(", ")
              }
            </small>
          </div>
        ))}

        <a
          className="download"
          href={result.annotated_image}
          download="vericlaim-detection.jpg"
        >
          <Download size={16}/>
          Download annotated image
        </a>
      </Panel>
    </>}
  </>;
}

/* =========================================================
   DOCUMENT INTELLIGENCE
========================================================= */

function Documents() {
  const [file, setFile] = useState(null);
  const [claimId, setClaimId] = useState("");
  const [policyId, setPolicyId] = useState("");
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function analyze() {
    setBusy(true);
    setError("");
    setResult(null);

    try {
      setResult(
        await api.document(
          file,
          claimId.trim(),
          policyId.trim()
        )
      );
    } catch(e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return <>
    <Panel
      title="Document Intelligence"
      subtitle="PDF extraction, OCR and structured evidence"
    >
      <div className="form-grid">
        <label>
          Expected claim ID
          <input
            value={claimId}
            disabled={busy}
            onChange={e => setClaimId(e.target.value)}
            placeholder="Enter claim identifier"
          />
        </label>

        <label>
          Expected policy ID
          <input
            value={policyId}
            disabled={busy}
            onChange={e => setPolicyId(e.target.value)}
            placeholder="Enter policy identifier"
          />
        </label>
      </div>

      <label className="upload">
        <FileSearch size={42}/>

        <strong>
          {file?.name ?? "Select a PDF document"}
        </strong>

        <span>
          Repair estimate, insurance policy or accident report
        </span>

        <input
          type="file"
          accept=".pdf"
          disabled={busy}
          onChange={e => {
            setFile(e.target.files[0]);
            setResult(null);
          }}
        />
      </label>

      <button
        disabled={
          !file ||
          !claimId.trim() ||
          !policyId.trim() ||
          busy
        }
        onClick={analyze}
      >
        <FileSearch size={18}/>
        {busy ? "Extracting..." : "Analyze document"}
      </button>

      {error && <div className="error">{error}</div>}
    </Panel>

    {result && <>
      <Panel title="Extraction results">
        <Badge value={result.status}/>

        <div className="detail-grid">
          <div>
            <small>Document type</small>
            <strong>{format(result.document_type)}</strong>
          </div>

          <div>
            <small>Extraction method</small>
            <strong>{format(result.extraction_method)}</strong>
          </div>

          <div>
            <small>Ownership verified</small>
            <strong>
              {result.ownership_verified ? "Yes" : "No"}
            </strong>
          </div>

          <div>
            <small>Processing time</small>
            <strong>{result.processing_time_seconds}s</strong>
          </div>
        </div>

        <pre>
          {JSON.stringify(result.fields, null, 2)}
        </pre>

        {result.consistency?.issues?.map((issue,i) => (
          <div className="warning" key={i}>
            {format(issue)}
          </div>
        ))}
      </Panel>

      <EvidenceTable evidence={result.evidences ?? []}/>
    </>}
  </>;
}

/* =========================================================
   KNOWLEDGE GRAPH EXPLORER
========================================================= */

function Graph({ claims, selected, setSelected }) {
  const [graph, setGraph] = useState(null);
  const [node, setNode] = useState(null);
  const [error, setError] = useState("");
  const [width, setWidth] = useState(700);

  const container = useRef(null);
  const graphRef = useRef(null);

  useEffect(() => {
    if (!selected) return;

    let active = true;

    setGraph(null);
    setNode(null);
    setError("");

    api.graph(selected).then(data => {
      if (active) {
        setGraph({
          nodes: data.nodes,
          links: data.edges
        });
      }
    }).catch(e => {
      if (active) setError(e.message);
    });

    return () => {active = false;};
  }, [selected]);

  useEffect(() => {
    if (!container.current) return;

    const observer = new ResizeObserver(entries =>
      setWidth(entries[0].contentRect.width)
    );

    observer.observe(container.current);

    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (!graph) return;

    const frame = requestAnimationFrame(() => {
      const instance = graphRef.current;

      if (!instance) return;

      instance.d3Force("charge")?.strength(-220);
      instance.d3Force("link")?.distance(85);
      instance.d3ReheatSimulation();
    });

    return () => cancelAnimationFrame(frame);
  }, [graph]);

  const colors = {
    Claim: "#38bdf8",
    Policy: "#14b8a6",
    Incident: "#f97316",
    Evidence: "#a78bfa",
    Document: "#94a3b8",
    RepairEstimate: "#eab308",
    Damage: "#ec4899",
    Decision: "#22c55e",
    ContractClause: "#2dd4bf",
    FraudSignal: "#ef4444"
  };

  return <>
    <Panel
      title="Knowledge Graph Explorer"
      subtitle="Live relationships retrieved from Neo4j"
    >
      <div className="toolbar">
        <select
          value={selected}
          onChange={e => setSelected(e.target.value)}
        >
          {claims.map(c => (
            <option key={c.claim_id}>
              {c.claim_id}
            </option>
          ))}
        </select>

        <button
          className="secondary"
          disabled={!graph}
          onClick={() => graphRef.current?.zoomToFit(500, 60)}
        >
          <Network size={16}/>
          Fit graph
        </button>
      </div>

      {error && <div className="error">{error}</div>}

      <div className="kg-interactive-layout">
      <div className="graph-canvas" ref={container}>
        {graph ? (
          <ForceGraph2D
            ref={graphRef}
            width={width}
            height={520}
            graphData={graph}
            backgroundColor="#0b1220"
            nodeLabel={n => `${n.type}: ${n.label}`}
            nodeColor={n => colors[n.type] ?? "#94a3b8"}
            nodeVal={n => ({
              Claim: 5,
              Decision: 5,
              FraudSignal: 3.5,
              ContractClause: 2.8,
              Policy: 2.5,
              Incident: 2.5,
              Document: 2,
              RepairEstimate: 2,
              Damage: 2,
              Evidence: 1.2
            }[n.type] ?? 1)}
            nodeCanvasObjectMode={() => "after"}
            nodeCanvasObject={(node, ctx, globalScale) => {
              if (
                globalScale < 1.2 &&
                !["Claim", "Decision", "FraudSignal"].includes(node.type)
              ) return;

              const p = node.properties || {};

              const labels = {
                Claim: p.claim_id?.startsWith("CLM-NEW")
                  ? "New Claim" : p.claim_id,
                Decision: p.route?.replaceAll("_", " "),
                ContractClause: p.clause_id,
                FraudSignal: p.rule_id,
                Evidence: p.evidence_id?.replace("ev-", ""),
                Policy: p.policy_id
              };

              const label = String(
                labels[node.type] || node.label || node.type
              );

              const fontSize = 11 / globalScale;

              ctx.font = `${fontSize}px sans-serif`;
              ctx.textAlign = "center";
              ctx.textBaseline = "top";
              ctx.fillStyle = "#e2e8f0";

              const radius = 4 * Math.sqrt(node.val || ({
                Claim: 5,
                Decision: 5,
                FraudSignal: 3.5,
                ContractClause: 2.8,
                Policy: 2.5,
                Incident: 2.5,
                Document: 2,
                RepairEstimate: 2,
                Damage: 2,
                Evidence: 1.2
              }[node.type] ?? 1));

              ctx.fillText(
                label,
                node.x,
                node.y + radius + 3 / globalScale
              );
            }}
            nodeRelSize={4}
            linkColor={link => ({
              HAS_DECISION: "#22c55e",
              JUSTIFIED_BY: "#a78bfa",
              APPLIES_CLAUSE: "#2dd4bf",
              HAS_SIGNAL: "#ef4444",
              BASED_ON: "#f59e0b"
            }[link.label] ?? "#475569")}
            linkWidth={link =>
              ["HAS_DECISION", "HAS_SIGNAL", "APPLIES_CLAUSE"]
                .includes(link.label) ? 2 : 0.8
            }
            linkDirectionalArrowLength={4}
            linkDirectionalArrowRelPos={1}
            linkLabel="label"
            enablePointerInteraction={true}
            enableNodeDrag={true}
            enableZoomInteraction={true}
            enablePanInteraction={true}

            onNodeClick={(clickedNode) => {
              console.log("Selected node:", clickedNode.id);
              setNode({...clickedNode});
            }}

            onNodeHover={hoveredNode => {
              if (container.current) {
                container.current.style.cursor =
                  hoveredNode ? "pointer" : "grab";
              }
            }}

            nodePointerAreaPaint={(node, color, ctx) => {
              const values = {
                Claim: 5,
                Decision: 5,
                FraudSignal: 3.5,
                ContractClause: 2.8,
                Policy: 2.5,
                Incident: 2.5,
                Document: 2,
                RepairEstimate: 2,
                Damage: 2,
                Evidence: 1.2
              };

              const radius =
                4 * Math.sqrt(values[node.type] ?? 1);

              ctx.beginPath();
              ctx.arc(
                node.x,
                node.y,
                radius + 2,
                0,
                2 * Math.PI
              );

              ctx.fillStyle = color;
              ctx.fill();
            }}

            onEngineStop={() => {
              graphRef.current?.zoomToFit(500, 45);
            }}
            d3AlphaDecay={0.025}
            d3VelocityDecay={0.35}
            cooldownTicks={180}
          />
        ) : (
          <Empty text={error ? "Graph unavailable" : "Loading graph..."}/>
        )}
      </div>

      <aside className="kg-inspector" id="selected-node-details">

        <div className="kg-inspector-heading">
          <Network size={19}/>
          <h3>Node Inspector</h3>
        </div>

        <p className="kg-inspector-description">
          Select a node in the graph to inspect its properties.
        </p>

        <select
          className="kg-node-select"
          value={node?.id ?? ""}
          onChange={event => {
            const selectedNode = graph?.nodes.find(
              n => String(n.id) === event.target.value
            );

            setNode(selectedNode ? {...selectedNode} : null);
          }}
        >
          <option value="">Select a node...</option>

          {graph?.nodes.map(n => (
            <option key={n.id} value={n.id}>
              {n.type} — {n.label}
            </option>
          ))}
        </select>

        {node ? (
          <>
            <div className="kg-selected-type">
              <span style={{
                background: colors[node.type] ?? "#94a3b8"
              }}/>
              {node.type}
            </div>

            <h4 className="kg-selected-label">
              {node.label}
            </h4>

            <div className="kg-properties">
              {Object.entries(node.properties || {}).map(
                ([key, value]) => (
                  <div className="kg-property" key={key}>
                    <span>{key.replaceAll("_", " ")}</span>
                    <pre>{
                      value == null ? "—" :
                      typeof value === "object"
                        ? JSON.stringify(value, null, 2)
                        : String(value)
                    }</pre>
                  </div>
                )
              )}
            </div>

            <button
              type="button"
              className="secondary kg-clear"
              onClick={() => setNode(null)}
            >
              Clear selection
            </button>
          </>
        ) : (
          <div className="kg-inspector-empty">
            <Search size={32}/>
            <strong>No node selected</strong>
            <p>Click a node or use the selector above.</p>
          </div>
        )}

      </aside>
      </div>

      <div className="legend">
        {Object.entries(colors).map(([type,color]) => (
          <span key={type}>
            <i style={{background:color}}/>
            {type}
          </span>
        ))}
      </div>

      {graph && (
        <p className="muted">
          {graph.nodes.length} nodes ·
          {" "}{graph.links.length} relationships ·
          {" "}Click a node to inspect its properties
        </p>
      )}
    </Panel>

    {node && (
      <Panel title={node.label} subtitle={node.type}>
        <pre>
          {JSON.stringify(node.properties, null, 2)}
        </pre>
      </Panel>
    )}
  </>;
}

/* =========================================================
   EXPLAINABLE AI
========================================================= */

function Explainable({
  claims, selected, setSelected, detail
}) {
  const result = detail?.analysis;

  return <>
    <Panel
      title="Explainable AI"
      subtitle="Evidence-grounded fraud and contract reasoning"
    >
      <select
        value={selected}
        onChange={e => setSelected(e.target.value)}
      >
        {claims.map(c => (
          <option key={c.claim_id}>
            {c.claim_id}
          </option>
        ))}
      </select>
    </Panel>

    {!result ? (
      <Empty text="No analysis available."/>
    ) : <>
      <div className="metrics">
        <Metric
          label="Fraud risk score"
          value={result.fraud_assessment.score.toFixed(2)}
          icon={ShieldCheck}
          color="amber"
          note="Rule-based score"
        />

        <Metric
          label="Rule coverage"
          value={percent(
            result.fraud_assessment.assessment_coverage
          )}
          icon={Activity}
          color="blue"
          note="Weighted assessment coverage"
        />

        <Metric
          label="Triggered rules"
          value={
            result.fraud_assessment.triggered_rules.length
          }
          icon={AlertTriangle}
          color="purple"
          note="Material signals"
        />
      </div>

      {result.fraud_assessment.rule_results.map(rule => (
        <Panel
          key={rule.rule_id}
          title={`${rule.rule_id} — ${rule.rule_name}`}
        >
          <div className="toolbar">
            <Badge value={rule.status}/>

            <span>
              Contribution: {rule.contribution?.toFixed(2)}
            </span>
          </div>

          <p className="explanation">
            {rule.explanation}
          </p>

          {rule.evidence_ids?.map(id => (
            <div className="citation mono" key={id}>
              {id}
            </div>
          ))}

          {rule.graph_paths?.length > 0 && (
            <details>
              <summary>View verified graph paths</summary>

              <pre>
                {JSON.stringify(rule.graph_paths, null, 2)}
              </pre>
            </details>
          )}
        </Panel>
      ))}

      <Panel title="Final arbitration">
        <Badge value={result.decision.route}/>

        <p className="explanation">
          {result.decision.explanation}
        </p>

        <h4>Supporting citations</h4>

        {Array.isArray(result.decision.citations) ? (
          result.decision.citations.map((c, i) => (
            <div className="citation" key={i}>
              {typeof c === "string" ? c : (
                <>
                  <strong>
                    {c.evidence_id ?? c.clause_id ?? "Citation"}
                  </strong>
                  <small>{c.source_ref}</small>
                </>
              )}
            </div>
          ))
        ) : (
          <pre>
            {JSON.stringify(result.decision.citations ?? {}, null, 2)}
          </pre>
        )}
      </Panel>
    </>}
  </>;
}

/* =========================================================
   MAIN APPLICATION
========================================================= */

export default function App() {
  const [page, setPage] = useState("dashboard");
  const [dashboard, setDashboard] = useState(null);
  const [health, setHealth] = useState(null);
  const [selected, setSelected] = useState("CLM-SYN-001");
  const [detail, setDetail] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [mobile, setMobile] = useState(false);
  const [revision, setRevision] = useState(0);

  async function refresh() {
    try {
      const [d,h] = await Promise.all([
        api.dashboard(),
        api.health()
      ]);

      setDashboard(d);
      setHealth(h);
      setError("");
    } catch(e) {
      setError(e.message);
    }
  }

  useEffect(() => {
    refresh();
  }, []);

  useEffect(() => {
    let active = true;

    setDetail(null);

    api.claim(selected).then(d => {
      if(active) setDetail(d);
    }).catch(e => {
      if(active) setError(e.message);
    });

    return () => {active = false;};
  }, [selected, revision]);

  async function run(id) {
    setBusy(true);
    setError("");

    try {
      const result = id
        ? await api.analyze(id)
        : await api.analyzeAll();

      await refresh();

      setRevision(r => r + 1);

      if (!id && result.failures > 0) {
        throw new Error(
          `${result.failures} claim analyses failed`
        );
      }

    } catch(e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  function openClaim(id) {
    setSelected(id);
    setPage("claims");
  }

  const claims = dashboard?.claims ?? [];

  const title = navigation.find(
    n => n[0] === page
  )?.[1];

  return <div className="app">

    <aside className={`sidebar ${mobile ? "open" : ""}`}>

      <div className="brand">
        <div className="brand-icon">
          <ShieldCheck size={28}/>
        </div>

        <div>
          <strong>VeriClaim<span> AI</span></strong>
          <small>INSURANCE INTELLIGENCE</small>
        </div>
      </div>

      <div className="nav-label">WORKSPACE</div>

      <nav>
        {navigation.map(([id,label,Icon]) => (
          <button
            key={id}
            className={page===id ? "active" : ""}
            onClick={() => {
              setPage(id);
              setMobile(false);
            }}
          >
            <Icon size={19}/>
            {label}
          </button>
        ))}
      </nav>

      <div className="sidebar-bottom">
        <div className="connection">
          <i className={
            health?.status==="healthy"
              ? "online"
              : "offline"
          }/>

          {health?.status==="healthy"
            ? "Systems operational"
            : "Check API status"}
        </div>

        <small>
          VeriClaim v1.0 · Demo workspace
        </small>
      </div>

    </aside>

    <main>
      <header>
        <div className="header-title">

          <button
            className="mobile-toggle"
            onClick={() => setMobile(!mobile)}
          >
            {mobile ? <X/> : <Menu/>}
          </button>

          <div>
            <small>VeriClaim / Workspace</small>
            <h1>{title}</h1>
          </div>

        </div>

        <div className="header-actions">

          <span className="demo-label">
            SYNTHETIC DEMO
          </span>

          <button
            className="secondary"
            onClick={() => {
              refresh();
              setRevision(r => r + 1);
            }}
          >
            <RefreshCw size={17}/>
          </button>

          <button
            disabled={busy}
            onClick={() => run()}
          >
            <Play size={16}/>
            {busy ? "Processing..." : "Analyze all"}
          </button>

        </div>
      </header>

      <div className="content">

        {error && <div className="error">{error}</div>}

        {page==="dashboard" && (
          <Dashboard
            data={dashboard}
            health={health}
            onSelect={openClaim}
          />
        )}

        {page==="claims" && (
          <Claims
            claims={claims}
            selected={selected}
            setSelected={setSelected}
            detail={detail}
            run={run}
            busy={busy}
          />
        )}

        {page==="new-claim" && (
          <NewClaim
            onCreated={async (id) => {
              await refresh();
              setSelected(id);
              setRevision(r => r + 1);
            }}
            onOpen={openClaim}
          />
        )}

        {page==="forms" && <FormIntelligence/>}
        {page==="vision" && <Vision/>}

        {page==="documents" && <Documents/>}

        {page==="graph" && (
          <Graph
            key={revision}
            claims={claims}
            selected={selected}
            setSelected={setSelected}
          />
        )}

        {page==="xai" && (
          <Explainable
            claims={claims}
            selected={selected}
            setSelected={setSelected}
            detail={detail}
          />
        )}

        <footer>
          VeriClaim AI · Explainable multi-agent
          insurance analysis · Research prototype
        </footer>

      </div>
    </main>
  </div>;
}
