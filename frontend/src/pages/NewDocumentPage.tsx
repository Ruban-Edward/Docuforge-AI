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
    <div className="mx-auto max-w-3xl">
      <h2 className="text-2xl font-bold">New document</h2>
      <p className="mt-1 text-sm text-slate-600">
        Paste or upload your notes in any format. The AI will place them under your organisation&apos;s standard
        headings, and you&apos;ll be asked to fill in anything that&apos;s missing.
      </p>

      <form onSubmit={submit} className="mt-6 space-y-5 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block">
            <span className="mb-1 block text-sm font-medium text-slate-700">Template</span>
            <select
              value={templateId}
              onChange={(e) => setTemplateId(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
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
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </label>
        </div>
        {selectedTemplate?.description && <p className="-mt-2 text-xs text-slate-500">{selectedTemplate.description}</p>}

        <div>
          <div role="tablist" className="mb-3 inline-flex rounded-lg bg-slate-100 p-1 text-sm">
            {(['paste', 'upload'] as Mode[]).map((m) => (
              <button
                key={m}
                type="button"
                role="tab"
                aria-selected={mode === m}
                onClick={() => setMode(m)}
                className={`rounded-md px-4 py-1.5 font-medium ${mode === m ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600 hover:text-slate-900'}`}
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
                className="w-full rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm leading-relaxed"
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
                dragging ? 'border-blue-500 bg-blue-50' : 'border-slate-300 hover:border-slate-400'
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

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={!canSubmit || submitting}
            className="rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {submitting ? 'Reading your content…' : 'Continue'}
          </button>
        </div>
      </form>
    </div>
  );
}
