import {
  AlertTriangle,
  BarChart3,
  BookOpen,
  Braces,
  ClipboardList,
  Code2,
  Database,
  Download,
  FileJson,
  FlaskConical,
  Gavel,
  KeyRound,
  Layers3,
  ListRestart,
  MonitorDot,
  Play,
  Plus,
  RefreshCw,
  ScrollText,
  Settings,
  SplitSquareHorizontal,
  Upload
} from "lucide-react";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { apiGet, apiPatch, apiPost } from "./api/client";
import type {
  Artifact,
  Bootstrap,
  Experiment,
  ExperimentResults,
  LogRecord,
  ModelConfig,
  PromptVariant,
  Provider,
  ResearchCase,
  TaskItem,
  TaskSet
} from "./types";

type TabId =
  | "dashboard"
  | "cases"
  | "builder"
  | "tasks"
  | "prompts"
  | "models"
  | "evaluations"
  | "monitor"
  | "comparison"
  | "results"
  | "logs"
  | "exports"
  | "settings";

const tabs: Array<{ id: TabId; label: string; Icon: typeof FlaskConical }> = [
  { id: "dashboard", label: "Dashboard", Icon: FlaskConical },
  { id: "cases", label: "Cases", Icon: BookOpen },
  { id: "builder", label: "Builder", Icon: Layers3 },
  { id: "tasks", label: "Task Sets", Icon: ClipboardList },
  { id: "prompts", label: "Prompts", Icon: Braces },
  { id: "models", label: "Models", Icon: Database },
  { id: "evaluations", label: "Judge", Icon: Gavel },
  { id: "monitor", label: "Monitor", Icon: MonitorDot },
  { id: "comparison", label: "Compare", Icon: SplitSquareHorizontal },
  { id: "results", label: "Results", Icon: BarChart3 },
  { id: "logs", label: "Logs", Icon: ScrollText },
  { id: "exports", label: "Export", Icon: Download },
  { id: "settings", label: "Settings", Icon: Settings }
];

const extractionSchema = {
  type: "object",
  properties: {
    person_name: { type: ["string", "null"] },
    company: { type: ["string", "null"] },
    date: { type: ["string", "null"] },
    requested_action: { type: ["string", "null"] },
    urgency: { enum: ["low", "medium", "high", "unknown"] }
  },
  required: ["person_name", "company", "date", "requested_action", "urgency"],
  additionalProperties: false
};

const zeroShotTemplate = `Extract the requested fields from the input. Return only valid JSON matching this schema:

{
  "person_name": "string|null",
  "company": "string|null",
  "date": "string|null",
  "requested_action": "string|null",
  "urgency": "low|medium|high|unknown"
}

Input:
{{input_text}}`;

function App() {
  const [activeTab, setActiveTab] = useState<TabId>("dashboard");
  const [boot, setBoot] = useState<Bootstrap | null>(null);
  const [selectedCaseId, setSelectedCaseId] = useState("");
  const [selectedTaskSetId, setSelectedTaskSetId] = useState("");
  const [selectedExperimentId, setSelectedExperimentId] = useState("");
  const [selectedModelIds, setSelectedModelIds] = useState<string[]>(["model-mock-json-extractor"]);
  const [selectedJudgeModelId, setSelectedJudgeModelId] = useState("model-google-gemini-31-pro-medium");
  const [maxJudgePairs, setMaxJudgePairs] = useState(12);
  const [taskItems, setTaskItems] = useState<TaskItem[]>([]);
  const [variants, setVariants] = useState<PromptVariant[]>([]);
  const [results, setResults] = useState<ExperimentResults | null>(null);
  const [logs, setLogs] = useState<LogRecord[]>([]);
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [status, setStatus] = useState("Connecting to local backend...");
  const [busy, setBusy] = useState(false);
  const [caseForm, setCaseForm] = useState({
    title: "New structured extraction research case",
    research_question: "Does the prompt treatment improve structured JSON extraction on this task set?",
    hypothesis: "The treatment prompt will improve schema compliance without changing the model or tools.",
    motivation: "Measure prompt effects under controlled local conditions."
  });
  const [taskImportText, setTaskImportText] = useState(
    JSON.stringify({
      external_id: "custom-001",
      input_payload: { input_text: "Nora at Stark needs the onboarding checklist tomorrow morning" },
      expected_output: {
        person_name: "Nora",
        company: "Stark",
        date: "tomorrow morning",
        requested_action: "send the onboarding checklist",
        urgency: "medium"
      }
    })
  );
  const [experimentForm, setExperimentForm] = useState({
    name: "Prompt treatment comparison",
    hypothesis: "The treatment variant should improve field accuracy and schema compliance.",
    repeats_per_cell: 1
  });
  const [promptForm, setPromptForm] = useState({
    name: "New controlled variant",
    technique_type: "zero_shot",
    system_message: "You extract structured request data for a local research experiment.",
    developer_message: "Return only JSON. Do not include prose or markdown.",
    user_message_template: zeroShotTemplate,
    notes: "Controlled prompt variant."
  });

  const selectedCase = boot?.research_cases.find((item) => item.id === selectedCaseId) ?? null;
  const selectedTaskSet = boot?.task_sets.find((item) => item.id === selectedTaskSetId) ?? null;
  const selectedExperiment = boot?.experiments.find((item) => item.id === selectedExperimentId) ?? null;
  const mockProvider = boot?.providers.find((provider) => provider.adapter_type === "mock");
  const selectedModels = useMemo(
    () => (boot?.models ?? []).filter((model) => selectedModelIds.includes(model.id)),
    [boot?.models, selectedModelIds]
  );
  const liveSelected = selectedModels.some((model) => model.provider_id !== "provider-mock");

  const activeFailures = results?.runs.filter((run) => run.status === "failed") ?? [];
  const latestComparison = results?.comparisons[0] ?? null;

  useEffect(() => {
    refreshAll().catch((error) => setStatus(`Backend connection failed: ${error.message}`));
  }, []);

  useEffect(() => {
    if (selectedExperiment?.model_ids?.length) {
      setSelectedModelIds(selectedExperiment.model_ids);
    }
  }, [selectedExperiment?.id, selectedExperiment?.model_ids]);

  useEffect(() => {
    const models = boot?.models ?? [];
    if (models.some((model) => model.id === selectedJudgeModelId)) return;
    const preferred = models.find((model) => model.id === "model-google-gemini-31-pro-medium");
    const fallback = models.find((model) => model.id === "model-mock-json-extractor") ?? models.find((model) => model.enabled);
    if (preferred ?? fallback) setSelectedJudgeModelId((preferred ?? fallback)!.id);
  }, [boot?.models, selectedJudgeModelId]);

  async function refreshAll(nextExperimentId = selectedExperimentId, nextCaseId = selectedCaseId, nextTaskSetId = selectedTaskSetId) {
    const bootstrap = await apiGet<Bootstrap>("/bootstrap");
    const experimentId = nextExperimentId || bootstrap.default_experiment_id || bootstrap.experiments[0]?.id || "";
    const taskSetId =
      nextTaskSetId ||
      bootstrap.experiments.find((experiment) => experiment.id === experimentId)?.task_set_id ||
      bootstrap.task_sets[0]?.id ||
      "";
    const caseId =
      nextCaseId && bootstrap.research_cases.some((item) => item.id === nextCaseId)
        ? nextCaseId
        : bootstrap.default_research_case_id || bootstrap.research_cases[0]?.id || "";
    setBoot(bootstrap);
    setSelectedCaseId(caseId);
    setSelectedExperimentId(experimentId);
    setSelectedTaskSetId(taskSetId);
    await refreshExperiment(experimentId, taskSetId);
    setStatus("Connected to local backend. Model runs use selected backend providers.");
  }

  async function refreshExperiment(experimentId = selectedExperimentId, taskSetId = selectedTaskSetId) {
    if (!experimentId) return;
    const [taskRows, promptRows, resultPayload, logRows, artifactRows] = await Promise.all([
      taskSetId ? apiGet<TaskItem[]>(`/task-sets/${taskSetId}/items`) : Promise.resolve([]),
      apiGet<PromptVariant[]>(`/experiments/${experimentId}/prompt-variants`),
      apiGet<ExperimentResults>(`/experiments/${experimentId}/results`),
      apiGet<LogRecord[]>(`/experiments/${experimentId}/logs`),
      apiGet<Artifact[]>("/artifacts")
    ]);
    setTaskItems(taskRows);
    setVariants(promptRows);
    setResults(resultPayload);
    setLogs(logRows);
    setArtifacts(artifactRows);
  }

  async function act(
    message: string,
    action: () => Promise<{ experimentId?: string; taskSetId?: string; caseId?: string } | unknown>,
    nextTab?: TabId
  ) {
    setBusy(true);
    setStatus(message);
    try {
      const selection = (await action()) as { experimentId?: string; taskSetId?: string; caseId?: string } | undefined;
      await refreshAll(selection?.experimentId ?? selectedExperimentId, selection?.caseId ?? selectedCaseId, selection?.taskSetId ?? selectedTaskSetId);
      if (nextTab) setActiveTab(nextTab);
      setStatus("Done. Data persisted in the local SQLite backend.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Action failed.");
    } finally {
      setBusy(false);
    }
  }

  async function createCase(event: FormEvent) {
    event.preventDefault();
    await act("Creating research case...", async () => {
      const created = await apiPost<ResearchCase>("/research-cases", caseForm);
      return { caseId: created.id };
    });
  }

  async function importTaskSet(event: FormEvent) {
    event.preventDefault();
    await act("Importing task set...", async () => {
      const imported = await apiPost<{ task_set: TaskSet }>("/task-sets/import", {
        name: "Imported structured extraction tasks",
        description: "User-imported JSONL task set.",
        content: taskImportText,
        format: "jsonl"
      });
      return { taskSetId: imported.task_set.id };
    });
  }

  async function createExperiment(event: FormEvent) {
    event.preventDefault();
    await act(
      "Creating experiment...",
      async () => {
        const created = await apiPost<Experiment>("/experiments", {
          research_case_id: selectedCaseId,
          task_set_id: selectedTaskSetId,
          name: experimentForm.name,
          hypothesis: experimentForm.hypothesis,
          repeats_per_cell: experimentForm.repeats_per_cell,
          model_ids: selectedModelIds.length ? selectedModelIds : ["model-mock-json-extractor"]
        });
        return { experimentId: created.id, taskSetId: created.task_set_id, caseId: created.research_case_id };
      },
      "prompts"
    );
  }

  async function createPromptVariant(event: FormEvent) {
    event.preventDefault();
    await act("Creating prompt variant...", async () => {
      await apiPost(`/experiments/${selectedExperimentId}/prompt-variants`, {
        ...promptForm,
        examples: [],
        output_schema: extractionSchema
      });
    });
  }

  async function createRunMatrix() {
    await act("Creating run matrix...", () => apiPost(`/experiments/${selectedExperimentId}/create-run-matrix`), "monitor");
  }

  async function saveModelSelection() {
    await act(
      "Saving selected models...",
      () => apiPatch(`/experiments/${selectedExperimentId}`, { model_ids: selectedModelIds.length ? selectedModelIds : ["model-mock-json-extractor"] }),
      "builder"
    );
  }

  async function runSelectedExperiment() {
    await act("Running selected experiment matrix...", () => apiPost(`/experiments/${selectedExperimentId}/run`), "results");
  }

  async function runJudgeEvaluator() {
    await act(
      "Running pairwise judge evaluator...",
      () =>
        apiPost(`/experiments/${selectedExperimentId}/evaluate`, {
          evaluation_type: "judge",
          judge_model_id: selectedJudgeModelId,
          max_pairs: maxJudgePairs
        }),
      "evaluations"
    );
  }

  async function rerunFailed() {
    await act("Rerunning failed cells...", () => apiPost(`/experiments/${selectedExperimentId}/rerun-failed`), "monitor");
  }

  function toggleModelSelection(modelId: string) {
    setSelectedModelIds((current) => {
      if (current.includes(modelId)) {
        const next = current.filter((id) => id !== modelId);
        return next.length ? next : ["model-mock-json-extractor"];
      }
      return [...current.filter((id) => id !== "model-mock-json-extractor"), modelId];
    });
  }

  async function exportArtifact(kind: "jsonl" | "csv" | "markdown") {
    await act(`Exporting ${kind.toUpperCase()}...`, () => apiPost(`/experiments/${selectedExperimentId}/export/${kind}`), "exports");
  }

  async function selectExperiment(id: string) {
    const experiment = boot?.experiments.find((item) => item.id === id);
    setSelectedExperimentId(id);
    if (experiment) setSelectedTaskSetId(experiment.task_set_id);
    await refreshExperiment(id, experiment?.task_set_id ?? selectedTaskSetId);
  }

  const dashboardWarnings = useMemo(() => {
    const warnings = [];
    if ((results?.summary.total ?? 0) > 0 && (results?.summary.total ?? 0) < 30) warnings.push("Small sample size: avoid statistical certainty.");
    if (boot?.models.some((model) => model.input_cost_per_million === null && model.provider_id !== "provider-mock")) warnings.push("Some live provider prices are placeholders.");
    if (!mockProvider?.enabled) warnings.push("Mock provider is not enabled.");
    if (liveSelected && !boot?.health.live_provider_calls_allowed) warnings.push("Live provider model selected, but paid calls are locked by PROMPTLAB_ALLOW_LIVE_PROVIDER_CALLS.");
    if (liveSelected && selectedModels.some((model) => !providerForModel(boot?.providers ?? [], model)?.api_key_configured)) warnings.push("One or more selected live providers is missing an environment API key.");
    return warnings;
  }, [boot?.health.live_provider_calls_allowed, boot?.models, boot?.providers, liveSelected, mockProvider?.enabled, results?.summary.total, selectedModels]);

  return (
    <div className="app-shell">
      <aside className="sidebar" aria-label="Primary navigation">
        <div className="brand-mark">
          <FlaskConical aria-hidden="true" />
          <span>AI PromptLab</span>
        </div>
        <nav>
          {tabs.map(({ id, label, Icon }) => (
            <button key={id} className={activeTab === id ? "nav-button active" : "nav-button"} onClick={() => setActiveTab(id)}>
              <Icon aria-hidden="true" />
              <span>{label}</span>
            </button>
          ))}
        </nav>
      </aside>

      <main className="workspace">
        <header className="topbar">
          <div>
            <p className="eyebrow">Local-first research workbench</p>
            <h1>{selectedExperiment?.name ?? "Context Engineering Lab"}</h1>
          </div>
          <div className="topbar-actions">
            <span className="provider-pill">{boot?.health.database === "connected" ? "Backend connected" : "Backend offline"}</span>
            <button className="secondary-button" onClick={() => refreshAll()}>
              <RefreshCw aria-hidden="true" /> Refresh
            </button>
            <button className="primary-button" disabled={busy || !selectedExperimentId} onClick={runSelectedExperiment}>
              <Play aria-hidden="true" /> Run selected
            </button>
          </div>
        </header>

        <div className="status-row" role="status">
          {status}
        </div>

        {activeTab === "dashboard" && (
          <section className="page-section">
            <div className="metric-grid">
              <Metric label="Research cases" value={boot?.research_cases.length ?? 0} />
              <Metric label="Task items" value={taskItems.length} />
              <Metric label="Prompt variants" value={variants.length} />
              <Metric label="Run cells" value={results?.summary.total ?? 0} />
            </div>
            <section className="panel">
              <div className="section-heading">
                <div>
                  <p className="eyebrow">Active experiment</p>
                  <h2>{selectedExperiment?.name ?? "No experiment selected"}</h2>
                </div>
                <SegmentedSelect value={selectedExperimentId} onChange={selectExperiment} options={(boot?.experiments ?? []).map((item) => ({ value: item.id, label: item.name }))} />
              </div>
              <div className="run-strip">
                <span>{selectedCase?.title ?? "No case"}</span>
                <span>{selectedTaskSet?.name ?? "No task set"}</span>
                <span>{selectedExperiment?.repeats_per_cell ?? 0} repeats</span>
                <strong>${(results?.summary.cost_so_far ?? 0).toFixed(4)} cost so far</strong>
              </div>
              {dashboardWarnings.length > 0 && (
                <div className="warning-list">
                  {dashboardWarnings.map((warning) => (
                    <span key={warning}>
                      <AlertTriangle aria-hidden="true" /> {warning}
                    </span>
                  ))}
                </div>
              )}
            </section>
          </section>
        )}

        {activeTab === "cases" && (
          <section className="page-section two-pane">
            <section className="panel">
              <p className="eyebrow">Research cases</p>
              <h2>Create research case</h2>
              <form className="form-grid" onSubmit={createCase}>
                <label>
                  Title
                  <input value={caseForm.title} onChange={(event) => setCaseForm({ ...caseForm, title: event.target.value })} />
                </label>
                <label>
                  Research question
                  <textarea rows={3} value={caseForm.research_question} onChange={(event) => setCaseForm({ ...caseForm, research_question: event.target.value })} />
                </label>
                <label>
                  Hypothesis
                  <textarea rows={3} value={caseForm.hypothesis} onChange={(event) => setCaseForm({ ...caseForm, hypothesis: event.target.value })} />
                </label>
                <button className="primary-button" disabled={busy}>
                  <Plus aria-hidden="true" /> Create case
                </button>
              </form>
            </section>
            <EntityList title="Existing cases" items={(boot?.research_cases ?? []).map((item) => ({ id: item.id, title: item.title, detail: item.research_question }))} activeId={selectedCaseId} onSelect={setSelectedCaseId} />
          </section>
        )}

        {activeTab === "tasks" && (
          <section className="page-section two-pane">
            <section className="panel">
              <p className="eyebrow">Task set manager</p>
              <h2>Create or import task set</h2>
              <form className="form-grid" onSubmit={importTaskSet}>
                <label>
                  JSONL import
                  <textarea className="code-text" rows={11} value={taskImportText} onChange={(event) => setTaskImportText(event.target.value)} />
                </label>
                <button className="primary-button" disabled={busy}>
                  <Upload aria-hidden="true" /> Import JSONL
                </button>
              </form>
            </section>
            <section className="panel">
              <div className="section-heading">
                <div>
                  <p className="eyebrow">Selected task set</p>
                  <h2>{selectedTaskSet?.name ?? "No task set"}</h2>
                </div>
                <SegmentedSelect
                  value={selectedTaskSetId}
                  onChange={(id) => setSelectedTaskSetId(id)}
                  options={(boot?.task_sets ?? []).map((item) => ({ value: item.id, label: `${item.name} (${item.task_count ?? 0})` }))}
                />
              </div>
              <div className="scroll-list">
                {taskItems.map((item) => (
                  <article className="mini-card" key={item.id}>
                    <strong>{item.external_id}</strong>
                    <p>{String(item.input_payload.input_text ?? "")}</p>
                    <code>{JSON.stringify(item.expected_output)}</code>
                  </article>
                ))}
              </div>
            </section>
          </section>
        )}

        {activeTab === "builder" && (
          <section className="page-section two-pane">
            <section className="panel">
              <p className="eyebrow">Experiment builder</p>
              <h2>Create experiment</h2>
              <form className="form-grid" onSubmit={createExperiment}>
                <label>
                  Research case
                  <select value={selectedCaseId} onChange={(event) => setSelectedCaseId(event.target.value)}>
                    {(boot?.research_cases ?? []).map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.title}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Task set
                  <select value={selectedTaskSetId} onChange={(event) => setSelectedTaskSetId(event.target.value)}>
                    {(boot?.task_sets ?? []).map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Experiment name
                  <input value={experimentForm.name} onChange={(event) => setExperimentForm({ ...experimentForm, name: event.target.value })} />
                </label>
                <label>
                  Hypothesis
                  <textarea rows={3} value={experimentForm.hypothesis} onChange={(event) => setExperimentForm({ ...experimentForm, hypothesis: event.target.value })} />
                </label>
                <label>
                  Repeats per cell
                  <input type="number" min={1} max={3} value={experimentForm.repeats_per_cell} onChange={(event) => setExperimentForm({ ...experimentForm, repeats_per_cell: Number(event.target.value) })} />
                </label>
                <button className="primary-button" disabled={busy}>
                  <Plus aria-hidden="true" /> Create experiment
                </button>
              </form>
            </section>
            <section className="panel">
              <p className="eyebrow">Matrix preview</p>
              <h2>Tasks × variants × models × repeats</h2>
              <div className="metric-grid compact">
                <Metric label="Tasks" value={taskItems.length} />
                <Metric label="Variants" value={variants.length} />
                <Metric label="Models" value={selectedModelIds.length || selectedExperiment?.model_ids.length || 1} />
                <Metric label="Repeats" value={selectedExperiment?.repeats_per_cell ?? 1} />
              </div>
              <div className="model-picker-block">
                <p className="eyebrow">Model picker</p>
                <ModelPicker
                  providers={boot?.providers ?? []}
                  models={(boot?.models ?? []).filter((model) => model.enabled || selectedModelIds.includes(model.id))}
                  selectedModelIds={selectedModelIds}
                  onToggle={toggleModelSelection}
                />
                <button className="secondary-button wide" disabled={busy || !selectedExperimentId} onClick={saveModelSelection}>
                  Save model selection
                </button>
              </div>
              <button className="secondary-button wide" disabled={busy || !selectedExperimentId} onClick={createRunMatrix}>
                <Layers3 aria-hidden="true" /> Create run matrix
              </button>
            </section>
          </section>
        )}

        {activeTab === "prompts" && (
          <section className="page-section two-pane">
            <section className="panel">
              <p className="eyebrow">Prompt variant editor</p>
              <h2>Create controlled variant</h2>
              <form className="form-grid" onSubmit={createPromptVariant}>
                <div className="two-column">
                  <label>
                    Name
                    <input value={promptForm.name} onChange={(event) => setPromptForm({ ...promptForm, name: event.target.value })} />
                  </label>
                  <label>
                    Technique
                    <input value={promptForm.technique_type} onChange={(event) => setPromptForm({ ...promptForm, technique_type: event.target.value })} />
                  </label>
                </div>
                <label>
                  System message
                  <textarea className="code-text" rows={3} value={promptForm.system_message} onChange={(event) => setPromptForm({ ...promptForm, system_message: event.target.value })} />
                </label>
                <label>
                  Developer message
                  <textarea className="code-text" rows={3} value={promptForm.developer_message} onChange={(event) => setPromptForm({ ...promptForm, developer_message: event.target.value })} />
                </label>
                <label>
                  User template
                  <textarea className="code-text" rows={10} value={promptForm.user_message_template} onChange={(event) => setPromptForm({ ...promptForm, user_message_template: event.target.value })} />
                </label>
                <button className="primary-button" disabled={busy || !selectedExperimentId}>
                  <Plus aria-hidden="true" /> Add variant
                </button>
              </form>
            </section>
            <section className="panel">
              <p className="eyebrow">Prompt inventory</p>
              <h2>{variants.length} variants</h2>
              <div className="scroll-list">
                {variants.map((variant) => (
                  <article className="mini-card" key={variant.id}>
                    <strong>{variant.name}</strong>
                    <p>{variant.technique_type}</p>
                    <code>hash {variant.hash.slice(0, 16)}</code>
                    <details>
                      <summary>Inspect template</summary>
                      <pre>{variant.user_message_template}</pre>
                    </details>
                  </article>
                ))}
              </div>
            </section>
          </section>
        )}

        {activeTab === "models" && (
          <ModelsPanel
            providers={boot?.providers ?? []}
            models={boot?.models ?? []}
            selectedModelIds={selectedModelIds}
            onToggleModel={toggleModelSelection}
            onSaveSelection={saveModelSelection}
            busy={busy || !selectedExperimentId}
          />
        )}

        {activeTab === "evaluations" && (
          <section className="page-section two-pane">
            <section className="panel">
              <p className="eyebrow">Judge evaluator</p>
              <h2>Pairwise output judging</h2>
              <div className="form-grid">
                <label>
                  Judge model
                  <select value={selectedJudgeModelId} onChange={(event) => setSelectedJudgeModelId(event.target.value)}>
                    {(boot?.models ?? [])
                      .filter((model) => model.enabled || model.id === "model-mock-json-extractor")
                      .map((model) => {
                        const provider = providerForModel(boot?.providers ?? [], model);
                        return (
                          <option key={model.id} value={model.id}>
                            {model.display_name} / {provider?.configuration_status ?? "unknown"}
                          </option>
                        );
                      })}
                  </select>
                </label>
                <label>
                  Max pairs
                  <input type="number" min={1} max={200} value={maxJudgePairs} onChange={(event) => setMaxJudgePairs(Number(event.target.value))} />
                </label>
                <button className="primary-button" disabled={busy || !selectedExperimentId} onClick={runJudgeEvaluator}>
                  <Gavel aria-hidden="true" /> Run judge evaluator
                </button>
              </div>
              <div className="warning-list">
                <span>
                  <AlertTriangle aria-hidden="true" /> Judge scores are evidence, not ground truth.
                </span>
                <span>
                  <AlertTriangle aria-hidden="true" /> Live judge models may add provider cost.
                </span>
              </div>
            </section>
            <section className="panel">
              <p className="eyebrow">Judge summary</p>
              <h2>{results?.judge_summary.judge_result_count ?? 0} judged pairs</h2>
              <div className="metric-grid compact">
                <Metric label="Avg judge score" value={formatPercent(results?.judge_summary.average_overall_score ?? 0)} />
                <Metric label="Avg confidence" value={formatPercent(results?.judge_summary.average_confidence ?? 0)} />
                <Metric label="Judge tokens" value={results?.judge_summary.total_tokens ?? 0} />
                <Metric label="Judge cost" value={`$${(results?.judge_summary.estimated_cost_usd ?? 0).toFixed(4)}`} />
              </div>
              <div className="scroll-list">
                {(results?.judge_results ?? []).slice(0, 20).map((judge) => (
                  <article className="mini-card" key={judge.id}>
                    <strong>
                      Preference {judge.preference} / {formatPercent(judge.overall_score)}
                    </strong>
                    <p>{judge.reasoning_summary}</p>
                    <code>{judge.judge_model?.display_name ?? judge.judge_model_id}</code>
                  </article>
                ))}
              </div>
            </section>
          </section>
        )}

        {activeTab === "monitor" && (
          <section className="page-section">
            <div className="metric-grid">
              <Metric label="Pending" value={results?.summary.pending ?? 0} />
              <Metric label="Succeeded" value={results?.summary.succeeded ?? 0} />
              <Metric label="Failed" value={results?.summary.failed ?? 0} />
              <Metric label="Total tokens" value={results?.summary.total_tokens ?? 0} />
            </div>
            <section className="panel">
              <div className="section-heading">
                <div>
                  <p className="eyebrow">Run monitor</p>
                  <h2>{progressPercent(results)}% complete</h2>
                </div>
                <div className="button-row">
                  <button className="secondary-button" onClick={createRunMatrix} disabled={busy}>
                    <Layers3 aria-hidden="true" /> Matrix
                  </button>
                  <button className="primary-button" onClick={runSelectedExperiment} disabled={busy}>
                    <Play aria-hidden="true" /> Run
                  </button>
                  <button className="danger-button" onClick={rerunFailed} disabled={busy || activeFailures.length === 0}>
                    <ListRestart aria-hidden="true" /> Rerun failed
                  </button>
                </div>
              </div>
              <div className="progress-track">
                <div style={{ width: `${progressPercent(results)}%` }} />
              </div>
              <RunTable runs={results?.runs ?? []} />
            </section>
          </section>
        )}

        {activeTab === "comparison" && (
          <section className="page-section">
            <div className="section-heading">
              <div>
                <p className="eyebrow">Side-by-side output comparison</p>
                <h2>{latestComparison ? latestComparison.task_item_id : "No comparison yet"}</h2>
              </div>
            </div>
            {latestComparison ? <Comparison comparison={latestComparison} /> : <EmptyPanel text="Run an experiment with at least two prompt variants to compare outputs." />}
          </section>
        )}

        {activeTab === "results" && (
          <section className="page-section">
            <div className="metric-grid">
              <Metric label="Valid JSON" value={`${Math.round((results?.aggregate.valid_json_rate ?? 0) * 100)}%`} />
              <Metric label="Schema compliance" value={`${Math.round((results?.aggregate.schema_compliance_rate ?? 0) * 100)}%`} />
              <Metric label="Field accuracy" value={`${Math.round((results?.aggregate.field_accuracy ?? 0) * 100)}%`} />
              <Metric label="Overall score" value={`${Math.round((results?.aggregate.overall_score ?? 0) * 100)}%`} />
              <Metric label="Judge pairs" value={results?.judge_summary.judge_result_count ?? 0} />
              <Metric label="Judge confidence" value={formatPercent(results?.judge_summary.average_confidence ?? 0)} />
            </div>
            <section className="panel">
              <p className="eyebrow">Results dashboard</p>
              <h2>Variant aggregate metrics</h2>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Variant</th>
                      <th>Valid JSON</th>
                      <th>Schema</th>
                      <th>Field accuracy</th>
                      <th>Missing fields</th>
                      <th>Extra fields</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(results?.by_variant ?? {}).map(([variantId, metrics]) => {
                      const variant = variants.find((item) => item.id === variantId);
                      return (
                        <tr key={variantId}>
                          <td>{variant?.name ?? variantId}</td>
                          <td>{formatPercent(metrics.valid_json_rate)}</td>
                          <td>{formatPercent(metrics.schema_compliance_rate)}</td>
                          <td>{formatPercent(metrics.field_accuracy)}</td>
                          <td>{metrics.missing_field_count}</td>
                          <td>{metrics.extra_field_count}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </section>
          </section>
        )}

        {activeTab === "logs" && (
          <section className="page-section">
            <section className="panel">
              <p className="eyebrow">Structured logs</p>
              <h2>{logs.length} events</h2>
              <div className="scroll-list">
                {logs.map((log) => (
                  <article className={`log-row ${log.level}`} key={log.id}>
                    <span>{log.level}</span>
                    <strong>{log.message}</strong>
                    <code>{log.entity_type}:{log.entity_id}</code>
                  </article>
                ))}
              </div>
            </section>
          </section>
        )}

        {activeTab === "exports" && (
          <section className="page-section two-pane">
            <section className="panel">
              <p className="eyebrow">Export and report</p>
              <h2>Generate artifacts</h2>
              <div className="button-column">
                <button className="secondary-button" onClick={() => exportArtifact("jsonl")} disabled={busy}>
                  <FileJson aria-hidden="true" /> JSONL run export
                </button>
                <button className="secondary-button" onClick={() => exportArtifact("csv")} disabled={busy}>
                  <Download aria-hidden="true" /> CSV metric export
                </button>
                <button className="secondary-button" onClick={() => exportArtifact("markdown")} disabled={busy}>
                  <ScrollText aria-hidden="true" /> Markdown report
                </button>
              </div>
            </section>
            <section className="panel">
              <p className="eyebrow">Generated artifacts</p>
              <h2>{artifacts.length} files</h2>
              <div className="scroll-list">
                {artifacts.map((artifact) => (
                  <article className="mini-card" key={artifact.id}>
                    <strong>{artifact.artifact_type.toUpperCase()}</strong>
                    <code>{artifact.path}</code>
                    <p>{artifact.size_bytes} bytes</p>
                  </article>
                ))}
              </div>
            </section>
          </section>
        )}

        {activeTab === "settings" && (
          <section className="page-section two-pane">
            <section className="panel">
              <p className="eyebrow">Provider safety</p>
              <h2>API keys are environment-only</h2>
              <div className="scroll-list">
                {(boot?.providers ?? []).map((provider) => (
                  <article className="mini-card" key={provider.id}>
                    <strong>{provider.name}</strong>
                    <p>{provider.privacy_notes}</p>
                    <code>{provider.configuration_status ?? "missing"} / {provider.enabled ? "enabled" : "disabled"}</code>
                  </article>
                ))}
              </div>
            </section>
            <section className="panel">
              <p className="eyebrow">Local paths</p>
              <h2>Storage</h2>
              <div className="provider-status">
                <p>Database: SQLite local backend</p>
                <p>Exports: `data/exports`</p>
                <p>Artifacts: `data/artifacts`</p>
                <p>No API keys are stored in database rows, logs, or exports.</p>
              </div>
            </section>
          </section>
        )}
      </main>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="metric">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

function SegmentedSelect({ value, onChange, options }: { value: string; onChange: (value: string) => void | Promise<void>; options: Array<{ value: string; label: string }> }) {
  return (
    <select className="compact-select" value={value} onChange={(event) => void onChange(event.target.value)}>
      {options.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}

function EntityList({ title, items, activeId, onSelect }: { title: string; items: Array<{ id: string; title: string; detail: string }>; activeId: string; onSelect: (id: string) => void }) {
  return (
    <section className="panel">
      <p className="eyebrow">{title}</p>
      <h2>{items.length} records</h2>
      <div className="scroll-list">
        {items.map((item) => (
          <button className={activeId === item.id ? "mini-card active" : "mini-card"} key={item.id} onClick={() => onSelect(item.id)}>
            <strong>{item.title}</strong>
            <p>{item.detail}</p>
          </button>
        ))}
      </div>
    </section>
  );
}

function ModelPicker({
  providers,
  models,
  selectedModelIds,
  onToggle
}: {
  providers: Provider[];
  models: ModelConfig[];
  selectedModelIds: string[];
  onToggle: (modelId: string) => void;
}) {
  return (
    <div className="model-picker">
      {models.map((model) => {
        const provider = providerForModel(providers, model);
        const selected = selectedModelIds.includes(model.id);
        const keyReady = model.provider_id === "provider-mock" || provider?.api_key_configured;
        return (
          <button key={model.id} className={selected ? "mini-card active" : "mini-card"} onClick={() => onToggle(model.id)} type="button">
            <strong>{model.display_name}</strong>
            <p>
              {provider?.name ?? model.provider_id} / {model.model_name}
            </p>
            <code>
              {model.provider_id === "provider-mock" ? "local mock" : keyReady ? "key configured" : "key missing"} / input ${model.input_cost_per_million ?? "?"}/M / output $
              {model.output_cost_per_million ?? "?"}/M
            </code>
          </button>
        );
      })}
    </div>
  );
}

function ModelsPanel({
  providers,
  models,
  selectedModelIds,
  onToggleModel,
  onSaveSelection,
  busy
}: {
  providers: Provider[];
  models: ModelConfig[];
  selectedModelIds: string[];
  onToggleModel: (modelId: string) => void;
  onSaveSelection: () => void;
  busy: boolean;
}) {
  return (
    <section className="page-section two-pane">
      <section className="panel">
        <p className="eyebrow">Provider and model selection</p>
        <h2>Configured providers</h2>
        <div className="scroll-list">
          {providers.map((provider) => (
            <article className="mini-card" key={provider.id}>
              <strong>{provider.name}</strong>
              <p>{provider.adapter_type} / {provider.configuration_status}</p>
              <code>{provider.base_url || "local adapter"}</code>
            </article>
          ))}
        </div>
      </section>
      <section className="panel">
        <div className="section-heading">
          <div>
            <p className="eyebrow">Models</p>
            <h2>{selectedModelIds.length} selected</h2>
          </div>
          <button className="primary-button" onClick={onSaveSelection} disabled={busy}>
            Save selection
          </button>
        </div>
        <ModelPicker providers={providers} models={models.filter((model) => model.enabled || selectedModelIds.includes(model.id))} selectedModelIds={selectedModelIds} onToggle={onToggleModel} />
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Model</th>
                <th>Provider</th>
                <th>JSON</th>
                <th>Price</th>
              </tr>
            </thead>
            <tbody>
              {models.map((model) => (
                <tr key={model.id}>
                  <td>{model.display_name}</td>
                  <td>{model.provider_id}</td>
                  <td>{model.supports_json_schema ? "yes" : "unknown"}</td>
                  <td>{model.input_cost_per_million === null ? "placeholder" : `$${model.input_cost_per_million}/M in / $${model.output_cost_per_million}/M out`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </section>
  );
}

function RunTable({ runs }: { runs: Array<{ id: string; status: string; task_item_id: string; prompt_variant_id: string; prompt_variant?: PromptVariant; latency_ms: number | null; error?: { message: string } | null }> }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Run</th>
            <th>Task</th>
            <th>Variant</th>
            <th>Status</th>
            <th>Latency</th>
            <th>Error</th>
          </tr>
        </thead>
        <tbody>
          {runs.slice(0, 80).map((run) => (
            <tr key={run.id}>
              <td>{run.id}</td>
              <td>{run.task_item_id}</td>
              <td>{run.prompt_variant?.name ?? run.prompt_variant_id}</td>
              <td><StatusBadge status={run.status} /></td>
              <td>{run.latency_ms ?? 0} ms</td>
              <td>{run.error?.message ?? ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  return <span className={`status-badge ${status}`}>{status}</span>;
}

function Comparison({ comparison }: { comparison: NonNullable<ExperimentResults["comparisons"][number]> }) {
  return (
    <div className="comparison-grid">
      <section className="panel">
        <p className="eyebrow">Task input</p>
        <h2>{comparison.task_item_id}</h2>
        <pre>{JSON.stringify(comparison.task_input, null, 2)}</pre>
        {comparison.judge_result && (
          <div className="judge-note">
            <p className="eyebrow">Judge</p>
            <strong>
              Preference {comparison.judge_result.preference} / {formatPercent(comparison.judge_result.overall_score)}
            </strong>
            <p>{comparison.judge_result.reasoning_summary}</p>
          </div>
        )}
      </section>
      {[comparison.left, comparison.right].map((run) => (
        <section className="panel" key={run.id}>
          <p className="eyebrow">{run.prompt_variant?.name}</p>
          <h2>{formatPercent(Number(run.evaluation?.metrics.overall_score ?? 0))}</h2>
          <pre>{run.output?.raw_text}</pre>
          <details>
            <summary>Rendered prompt and metadata</summary>
            <pre>{JSON.stringify(run.request_payload, null, 2)}</pre>
            <pre>{JSON.stringify({ token_usage: run.token_usage, response: run.response_payload }, null, 2)}</pre>
          </details>
        </section>
      ))}
    </div>
  );
}

function EmptyPanel({ text }: { text: string }) {
  return (
    <section className="empty-state">
      <Code2 aria-hidden="true" />
      <p>{text}</p>
    </section>
  );
}

function progressPercent(results: ExperimentResults | null): number {
  const total = results?.summary.total ?? 0;
  if (!total) return 0;
  const done = (results?.summary.succeeded ?? 0) + (results?.summary.failed ?? 0) + (results?.summary.canceled ?? 0);
  return Math.round((done / total) * 100);
}

function providerForModel(providers: Provider[], model: ModelConfig): Provider | undefined {
  return providers.find((provider) => provider.id === model.provider_id);
}

function formatPercent(value: number | undefined): string {
  return `${Math.round((value ?? 0) * 100)}%`;
}

export default App;
