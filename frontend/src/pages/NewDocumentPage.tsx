import { useEffect, useRef, useState, type DragEvent, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import toast from 'react-hot-toast';
import { documentsApi, errorMessage, templatesApi } from '../api';
import type { Template } from '../types';

const ACCEPTED = ['.docx', '.pdf', '.md', '.markdown', '.txt'];
const MAX_UPLOAD_MB = 20;
const DEFAULT_TEMPLATE_CODE = 'DEV-TASK-DOC';

type Mode = 'paste' | 'upload';

function extensionOf(name: string) {
  const dot = name.lastIndexOf('.');
  return dot >= 0 ? name.slice(dot).toLowerCase() : '';
}

function formatSize(bytes: number) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export default function NewDocumentPage() {
  const navigate = useNavigate();
  const fileInput = useRef<HTMLInputElement>(null);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [templateId, setTemplateId] = useState('');
  const [mode, setMode] = useState<Mode>('paste');
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    templatesApi
      .list()
      .then((list) => {
        setTemplates(list);
        const preferred = list.find((t) => t.code === DEFAULT_TEMPLATE_CODE) ?? list[0];
        if (preferred) setTemplateId(preferred.id);
      })
      .catch((error) => toast.error(errorMessage(error, 'Could not load templates')));
  }, []);

  const chooseFile = (candidate: File | undefined) => {
    if (!candidate) return;
    if (!ACCEPTED.includes(extensionOf(candidate.name))) {
      toast.error(`Unsupported file type. Use ${ACCEPTED.join(', ')}`);
      return;
    }
    if (candidate.size > MAX_UPLOAD_MB * 1024 * 1024) {
      toast.error(`File is larger than ${MAX_UPLOAD_MB} MB`);
      return;
    }
    setFile(candidate);
  };

  const onDrop = (event: DragEvent) => {
    event.preventDefault();
    setDragging(false);
    chooseFile(event.dataTransfer.files[0]);
  };

  const canSubmit = Boolean(templateId) && (mode === 'paste' ? content.trim().length > 0 : file !== null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!canSubmit) return;
    setSubmitting(true);
    try {
      const doc =
        mode === 'paste'
          ? await documentsApi.paste({ content, title: title.trim() || undefined, template_id: templateId })
          : await documentsApi.upload(file as File, title.trim() || undefined, templateId);
      doc.warnings.forEach((warning) => toast(warning, { icon: '⚠️', duration: 8000 }));
      navigate(`/documents/${doc.id}`, { state: { autoMap: true } });
    } catch (error) {
      toast.error(errorMessage(error, 'Could not read your content'));
      setSubmitting(false);
    }
  };

  const selectedTemplate = templates.find((t) => t.id === templateId);

  return (
    <div className="mx-auto max-w-4xl">
      <div>
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-600">Create</p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">New document</h1>
        <p className="mt-1 text-sm text-slate-500">Add source material and choose the standard template for your document.</p>
      </div>

      <form onSubmit={submit} className="surface mt-7 space-y-6 rounded-2xl p-5 md:p-7">
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block">
            <span className="mb-1 block text-sm font-medium text-slate-700">Template</span>
            <select
              value={templateId}
              onChange={(e) => setTemplateId(e.target.value)}
              className="field w-full rounded-lg px-3 py-2.5 text-sm"
            >
              {templates.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block">
            <span className="mb-1 block text-sm font-medium text-slate-700">
              Title <span className="font-normal text-slate-400">(optional)</span>
            </span>
            <input
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              maxLength={255}
              placeholder="Taken from your content if left empty"
              className="field w-full rounded-lg px-3 py-2.5 text-sm"
            />
          </label>
        </div>
        {selectedTemplate?.description && <p className="-mt-2 text-xs text-slate-500">{selectedTemplate.description}</p>}

        <div>
          <div role="tablist" className="mb-4 inline-flex rounded-lg border border-slate-200 bg-slate-50 p-1 text-sm">
            {(['paste', 'upload'] as Mode[]).map((m) => (
              <button
                key={m}
                type="button"
                role="tab"
                aria-selected={mode === m}
                onClick={() => setMode(m)}
                className={`rounded-md px-4 py-2 font-medium ${mode === m ? 'bg-white text-slate-900 shadow-sm ring-1 ring-slate-200' : 'text-slate-500 hover:text-slate-900'}`}
              >
                {m === 'paste' ? 'Paste text' : 'Upload file'}
              </button>
            ))}
          </div>

          {mode === 'paste' ? (
            <div>
              <textarea
                value={content}
                onChange={(e) => setContent(e.target.value)}
                rows={14}
                placeholder="Paste your task notes, a wiki page, an email… Markdown is fine."
                className="field min-h-64 w-full rounded-xl px-4 py-3 font-mono text-sm leading-relaxed"
              />
              <div className="mt-1 text-right text-xs text-slate-400">{content.length.toLocaleString()} characters</div>
            </div>
          ) : (
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              onClick={() => fileInput.current?.click()}
              onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && fileInput.current?.click()}
              role="button"
              tabIndex={0}
              className={`flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-12 text-center transition-colors ${
                dragging ? 'border-indigo-400 bg-indigo-50/70' : 'border-slate-250 hover:border-indigo-300 hover:bg-indigo-50/30'
              }`}
            >
              <input
                ref={fileInput}
                type="file"
                accept={ACCEPTED.join(',')}
                className="hidden"
                onChange={(e) => chooseFile(e.target.files?.[0])}
              />
              {file ? (
                <>
                  <div className="font-medium text-slate-900">{file.name}</div>
                  <div className="mt-1 text-sm text-slate-500">{formatSize(file.size)} · click to choose another</div>
                </>
              ) : (
                <>
                  <div className="font-medium text-slate-700">Drop a file here, or click to browse</div>
                  <div className="mt-1 text-sm text-slate-500">
                    .docx, .pdf, .md or .txt · up to {MAX_UPLOAD_MB} MB
                  </div>
                </>
              )}
            </div>
          )}
        </div>

        <div className="flex items-center justify-between border-t border-slate-100 pt-5">
          <p className="hidden text-xs text-slate-400 sm:block">Your source content remains private to this workspace.</p>
          <button
            type="submit"
            disabled={!canSubmit || submitting}
            className="primary-button h-10 px-5 text-sm disabled:cursor-not-allowed disabled:opacity-40"
          >
            {submitting ? 'Reading your content…' : 'Continue'}
          </button>
        </div>
      </form>
    </div>
  );
}
