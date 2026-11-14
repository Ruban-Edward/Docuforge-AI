import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import toast from 'react-hot-toast';
import { documentsApi, errorMessage } from '../api';
import type { DocumentDetail, DocumentSections, DocumentVersion, MappedSection } from '../types';

export default function DocumentPage() {
  const { id = '' } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const [doc, setDoc] = useState<DocumentDetail | null>(null);
  const [state, setState] = useState<DocumentSections | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [mapping, setMapping] = useState(false);
  const [mapError, setMapError] = useState<string | null>(null);
  const [showOriginal, setShowOriginal] = useState(false);
  const [versions, setVersions] = useState<DocumentVersion[]>([]);
  const autoMapStarted = useRef(false);

  const runMapping = useCallback(
    async (force = false) => {
      setMapping(true);
      setMapError(null);
      try {
        const result = await documentsApi.map(id, { force });
        setState(result);
        result.warnings.forEach((w) => toast(w, { icon: '⚠️', duration: 8000 }));
      } catch (error) {
        setMapError(errorMessage(error, 'AI mapping failed'));
      } finally {
        setMapping(false);
      }
    },
    [id],
  );

  useEffect(() => {
    let cancelled = false;
    Promise.all([documentsApi.get(id), documentsApi.sections(id), documentsApi.versions(id)])
      .then(([detail, sections, history]) => {
        if (cancelled) return;
        setDoc(detail);
        setState(sections);
        setVersions(history);
        const wantsAutoMap = (location.state as { autoMap?: boolean } | null)?.autoMap;
        if (wantsAutoMap && sections.sections.length === 0 && !autoMapStarted.current) {
          autoMapStarted.current = true; // StrictMode runs effects twice in dev: map only once
          navigate(location.pathname, { replace: true, state: null }); // a page refresh must not re-map
          runMapping();
        }
      })
      .catch((error) => !cancelled && setLoadError(errorMessage(error, 'Could not load this document')));
    return () => {
      cancelled = true;
    };
    // Load once per document; location/runMapping changes must not re-trigger mapping.
  }, [id]);

  const remap = () => {
    const userWork = state?.sections.filter((s) => s.status === 'filled' || s.status === 'skipped').length ?? 0;
    if (userWork && !window.confirm(`Re-running the AI will discard ${userWork} section(s) you edited or skipped. Continue?`)) {
      return;
    }
    runMapping(userWork > 0);
  };

  if (loadError) {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-red-800">
        {loadError} <Link to="/" className="ml-2 underline">Back to my documents</Link>
      </div>
    );
  }
  if (!doc || !state) return <div className="text-slate-500">Loading…</div>;

  const mapped = state.sections.length > 0;
  const required = state.sections.filter((s) => s.is_required);
  const requiredDone = required.filter((s) => s.status !== 'missing').length;

  return (
    <div className="mx-auto max-w-6xl">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link to="/" className="text-sm text-slate-500 hover:text-slate-700">← My documents</Link>
          <h2 className="mt-1 text-2xl font-bold">{doc.title}</h2>
          <p className="text-sm text-slate-500">
            {doc.source_type === 'upload' ? 'Uploaded file' : 'Pasted text'} · {doc.word_count.toLocaleString()} words
          </p>
        </div>
        {mapped && !mapping && (
          <button onClick={remap} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50">
            Re-run AI mapping
          </button>
        )}
      </div>

      {mapping && (
        <div className="mt-6 flex items-center gap-4 rounded-xl border border-blue-200 bg-blue-50 p-5" role="status">
          <div className="h-5 w-5 shrink-0 animate-spin rounded-full border-2 border-blue-600 border-t-transparent" />
          <div>
            <div className="font-medium text-blue-900">Placing your content under the template headings…</div>
            <div className="text-sm text-blue-800">This usually takes a few seconds.</div>
          </div>
        </div>
      )}

      {mapError && !mapping && (
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 p-5">
          <div className="text-red-800">{mapError}</div>
          <button onClick={() => runMapping()} className="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-700">
            Try again
          </button>
        </div>
      )}

      {!mapped && !mapping && !mapError && (
        <div className="mt-6 rounded-xl border border-slate-200 bg-white p-6 text-center">
          <p className="text-slate-600">This document hasn&apos;t been mapped to the template yet.</p>
          <button onClick={() => runMapping()} className="mt-4 rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-700">
            Map with AI
          </button>
        </div>
      )}

      {mapped && (
        <div className="mt-6 grid gap-6 lg:grid-cols-3">
          <div className="space-y-4 lg:col-span-2">
            {state.sections.map((section, index) => (
              <SectionCard key={section.section_key} documentId={id} section={section} number={index + 1} onChange={setState} />
            ))}
          </div>

          <aside className="space-y-4 lg:sticky lg:top-6 lg:self-start">
            <ProgressPanel
              state={state}
              requiredDone={requiredDone}
              requiredTotal={required.length}
              documentId={id}
              onChange={setState}
              versions={versions}
              onGenerated={(v) => setVersions((prev) => [v, ...prev])}
            />

            {state.unmapped_content.length > 0 && (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-4">
                <h3 className="text-sm font-semibold text-amber-900">Not placed in any section</h3>
                <p className="mt-1 text-xs text-amber-800">The AI found this in your notes but no heading fits. Add it to a section if it matters.</p>
                <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-amber-900">
                  {state.unmapped_content.map((item) => <li key={item}>{item}</li>)}
                </ul>
              </div>
            )}

            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <button onClick={() => setShowOriginal((v) => !v)} className="text-sm font-medium text-slate-700 hover:text-slate-900">
                {showOriginal ? 'Hide' : 'Show'} your original text
              </button>
              {showOriginal && (
                <pre className="mt-3 max-h-96 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-xs text-slate-700">{doc.content}</pre>
              )}
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}

function ProgressPanel({
  state,
  requiredDone,
  requiredTotal,
  documentId,
  onChange,
  versions,
  onGenerated,
}: {
  state: DocumentSections;
  requiredDone: number;
  requiredTotal: number;
  documentId: string;
  onChange: (s: DocumentSections) => void;
  versions: DocumentVersion[];
  onGenerated: (v: DocumentVersion) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [generating, setGenerating] = useState(false);

  const generate = async () => {
    setGenerating(true);
    try {
      const version = await documentsApi.generate(documentId);
      onGenerated(version);
      await documentsApi.download(documentId, version);
      toast.success(`Version ${version.version_number} generated`);
    } catch (error) {
      toast.error(errorMessage(error, 'Could not generate the document'));
    } finally {
      setGenerating(false);
    }
  };

  const download = async (version: DocumentVersion) => {
    try {
      await documentsApi.download(documentId, version);
    } catch (error) {
      toast.error(errorMessage(error, 'Download failed'));
    }
  };
  const skipRemaining = async () => {
    setBusy(true);
    try {
      onChange(await documentsApi.skipOptional(documentId));
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <h3 className="text-sm font-semibold text-slate-900">Progress</h3>
      <div className="mt-3 space-y-3 text-sm">
        <div>
          <div className="flex justify-between">
            <span className="text-slate-600">Mandatory sections</span>
            <span className="font-medium">{requiredDone} / {requiredTotal}</span>
          </div>
          <div className="mt-1 h-2 rounded-full bg-slate-100">
            <div
              className={`h-2 rounded-full transition-all ${requiredDone === requiredTotal ? 'bg-emerald-500' : 'bg-blue-500'}`}
              style={{ width: `${requiredTotal ? (requiredDone / requiredTotal) * 100 : 100}%` }}
            />
          </div>
        </div>
        {state.missing_optional.length > 0 && (
          <div className="flex items-center justify-between gap-2">
            <span className="text-slate-600">{state.missing_optional.length} optional section(s) undecided</span>
            <button onClick={skipRemaining} disabled={busy} className="shrink-0 text-sm font-medium text-blue-700 hover:text-blue-900 disabled:opacity-50">
              Skip all
            </button>
          </div>
        )}
      </div>

      <div className={`mt-4 rounded-lg p-3 text-sm ${state.ready_for_generation ? 'bg-emerald-50 text-emerald-900' : 'bg-slate-50 text-slate-600'}`}>
        {state.ready_for_generation
          ? 'All sections are complete. Generate the standardised Word document.'
          : state.missing_required.length > 0
            ? 'Fill in the mandatory sections marked in red.'
            : 'Fill or skip the remaining optional sections.'}
      </div>
      <button
        onClick={generate}
        disabled={!state.ready_for_generation || generating}
        className="mt-3 w-full rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-40"
      >
        {generating ? 'Generating…' : versions.length ? 'Generate new version (.docx)' : 'Generate document (.docx)'}
      </button>

      {versions.length > 0 && (
        <div className="mt-4 border-t border-slate-100 pt-3">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Generated versions</h4>
          <ul className="mt-2 space-y-1">
            {versions.map((v) => (
              <li key={v.version_number} className="flex items-center justify-between gap-2 text-sm">
                <span className="text-slate-600">
                  v{v.version_number} · {new Date(v.created_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}
                </span>
                <button onClick={() => download(v)} className="shrink-0 font-medium text-blue-700 hover:text-blue-900">
                  Download
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

const STATUS_STYLES: Record<MappedSection['status'], { label: string; chip: string; card: string }> = {
  mapped: { label: 'Found by AI', chip: 'bg-blue-50 text-blue-700', card: 'border-slate-200' },
  filled: { label: 'Written by you', chip: 'bg-emerald-50 text-emerald-700', card: 'border-slate-200' },
  missing: { label: 'Missing', chip: 'bg-red-50 text-red-700', card: 'border-slate-200' },
  skipped: { label: 'Skipped', chip: 'bg-slate-100 text-slate-500', card: 'border-slate-200 bg-slate-50' },
};

function SectionCard({
  documentId,
  section,
  number,
  onChange,
}: {
  documentId: string;
  section: MappedSection;
  number: number;
  onChange: (s: DocumentSections) => void;
}) {
  const missing = section.status === 'missing';
  const [editing, setEditing] = useState(missing);
  const [draft, setDraft] = useState(section.content ?? '');
  const [busy, setBusy] = useState(false);
  const [showEvidence, setShowEvidence] = useState(false);

  // Keep local state in step when the server state changes (e.g. after re-mapping).
  useEffect(() => {
    setEditing(section.status === 'missing');
    setDraft(section.content ?? '');
  }, [section.status, section.content]);

  const act = async (fn: () => Promise<DocumentSections>, success?: string) => {
    setBusy(true);
    try {
      onChange(await fn());
      if (success) toast.success(success);
    } catch (error) {
      toast.error(errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  const save = () => act(() => documentsApi.fill(documentId, section.section_key, draft), `${section.title} saved`);
  const skip = () => act(() => documentsApi.skip(documentId, section.section_key));
  const restore = () => act(() => documentsApi.restore(documentId, section.section_key));

  const style = STATUS_STYLES[section.status];
  const needsCheck = section.status === 'mapped' && (section.evidence_verified === false || section.confidence === 'low');
  const urgent = missing && section.is_required;

  return (
    <section
      aria-labelledby={`sec-${section.section_key}`}
      className={`rounded-xl border bg-white p-5 shadow-sm ${style.card} ${urgent ? 'border-l-4 border-l-red-500' : ''}`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <h3 id={`sec-${section.section_key}`} className="font-semibold text-slate-900">
          {number}. {section.title}
        </h3>
        <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${style.chip}`}>{style.label}</span>
        <span className="text-xs text-slate-400">{section.is_required ? 'Mandatory' : 'Optional'}</span>
        {needsCheck && (
          <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-800" title="The AI's supporting quotes could not be found in your text">
            Please check
          </span>
        )}
      </div>
      {section.description && (editing || section.status === 'skipped') && (
        <p className="mt-1 text-sm text-slate-500">{section.description}</p>
      )}

      {section.status === 'skipped' ? (
        <div className="mt-3 flex items-center justify-between text-sm text-slate-500">
          <span>This section will be left out of the document.</span>
          <button onClick={restore} disabled={busy} className="font-medium text-blue-700 hover:text-blue-900 disabled:opacity-50">
            Restore
          </button>
        </div>
      ) : editing ? (
        <div className="mt-3">
          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            rows={Math.min(14, Math.max(4, draft.split('\n').length + 1))}
            placeholder={urgent ? 'Required: write this section' : 'Write this section, or skip it'}
            aria-label={section.title}
            className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm leading-relaxed"
          />
          <div className="mt-2 flex flex-wrap justify-end gap-2">
            {!missing && (
              <button onClick={() => { setEditing(false); setDraft(section.content ?? ''); }} disabled={busy} className="rounded-lg px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-100">
                Cancel
              </button>
            )}
            {!section.is_required && (
              <button onClick={skip} disabled={busy} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50">
                Skip section
              </button>
            )}
            <button onClick={save} disabled={busy || !draft.trim()} className="rounded-lg bg-blue-600 px-4 py-1.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50">
              Save
            </button>
          </div>
        </div>
      ) : (
        <>
          <div className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-slate-800">{section.content}</div>
          <div className="mt-3 flex flex-wrap items-center gap-4 text-sm">
            <button onClick={() => setEditing(true)} className="font-medium text-blue-700 hover:text-blue-900">Edit</button>
            {!section.is_required && (
              <button onClick={skip} disabled={busy} className="text-slate-500 hover:text-slate-700 disabled:opacity-50">Skip</button>
            )}
            {section.evidence.length > 0 && (
              <button onClick={() => setShowEvidence((v) => !v)} className="text-slate-500 hover:text-slate-700">
                {showEvidence ? 'Hide' : 'Show'} source quotes ({section.evidence.length})
              </button>
            )}
          </div>
          {showEvidence && (
            <div className="mt-2 space-y-1 border-l-2 border-slate-200 pl-3">
              {section.evidence_verified === false && (
                <p className="text-xs font-medium text-amber-800">These quotes could not be found in your original text.</p>
              )}
              {section.evidence.map((quote) => (
                <p key={quote} className="text-xs italic text-slate-500">“{quote}”</p>
              ))}
            </div>
          )}
        </>
      )}
    </section>
  );
}
