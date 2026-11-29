import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { documentsApi, errorMessage } from '../api';
import type { DocumentSummary } from '../types';

export default function DocumentsPage() {
  const [documents, setDocuments] = useState<DocumentSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    documentsApi
      .list()
      .then(setDocuments)
      .catch((e) => setError(errorMessage(e, 'Could not load your documents')));
  }, []);

  return (
    <div className="mx-auto max-w-6xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-600">Workspace</p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">My documents</h1>
          <p className="mt-1 text-sm text-slate-500">Create, complete, and track your document workflows.</p>
        </div>
        <Link to="/documents/new" className="primary-button h-10 px-4 text-sm">
          <svg viewBox="0 0 24 24" fill="none" className="mr-2 h-4 w-4" aria-hidden="true"><path d="M12 5v14M5 12h14" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/></svg>
          Create document
        </Link>
      </div>

      {error && <div className="surface mt-6 rounded-xl border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</div>}
      {!documents && !error && (
        <div className="surface mt-6 grid grid-cols-1 gap-px overflow-hidden rounded-xl bg-slate-100">
          {[1, 2, 3].map((item) => (
            <div key={item} className="flex items-center gap-4 bg-white px-5 py-5">
              <div className="h-10 w-10 animate-pulse rounded-lg bg-slate-100" />
              <div className="flex-1"><div className="h-4 w-48 animate-pulse rounded bg-slate-100" /><div className="mt-2 h-3 w-32 animate-pulse rounded bg-slate-100" /></div>
            </div>
          ))}
        </div>
      )}

      {documents?.length === 0 && (
        <div className="surface mt-7 rounded-2xl px-6 py-16 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
            <svg viewBox="0 0 24 24" fill="none" className="h-6 w-6" aria-hidden="true"><path d="M7 3.5h7l3 3v14H7a2 2 0 0 1-2-2v-13a2 2 0 0 1 2-2Z" stroke="currentColor" strokeWidth="1.5"/><path d="M14 3.5v4h4M8.5 12h7M8.5 15.5h5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/></svg>
          </div>
          <h2 className="mt-4 text-lg font-semibold text-slate-900">No documents yet</h2>
          <p className="mx-auto mt-1 max-w-md text-sm leading-6 text-slate-500">Start with pasted notes or an uploaded file. DocuForge will structure them into your organisation’s template.</p>
          <Link to="/documents/new" className="primary-button mt-5 h-10 px-4 text-sm">Create your first document</Link>
        </div>
      )}

      {documents && documents.length > 0 && (
        <div className="surface mt-7 overflow-hidden rounded-xl">
          <div className="hidden grid-cols-[minmax(0,1fr)_150px_140px_36px] items-center border-b border-slate-100 px-5 py-3 text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-400 sm:grid">
            <span>Document</span><span>Source</span><span>Updated</span><span />
          </div>
          <ul className="divide-y divide-slate-100">
            {documents.map((doc) => (
              <li key={doc.id}>
                <Link to={`/documents/${doc.id}`} className="grid items-center gap-3 px-5 py-4 hover:bg-slate-50/80 sm:grid-cols-[minmax(0,1fr)_150px_140px_36px]">
                  <div className="flex min-w-0 items-center gap-3">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-indigo-100 bg-indigo-50 text-indigo-600">
                      <svg viewBox="0 0 24 24" fill="none" className="h-5 w-5" aria-hidden="true"><path d="M7 3.5h7l3 3v14H7a2 2 0 0 1-2-2v-13a2 2 0 0 1 2-2Z" stroke="currentColor" strokeWidth="1.5"/><path d="M14 3.5v4h4" stroke="currentColor" strokeWidth="1.5"/></svg>
                    </div>
                    <div className="min-w-0">
                      <div className="truncate text-sm font-semibold text-slate-900">{doc.title}</div>
                      <div className="mt-0.5 truncate text-xs text-slate-400">DOC-{doc.id.slice(0, 6).toUpperCase()}</div>
                    </div>
                  </div>
                  <div className="text-xs text-slate-500">{doc.source_type === 'upload' ? 'Uploaded file' : 'Pasted text'}</div>
                  <div className="text-xs text-slate-500">{new Date(doc.updated_at).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })}</div>
                  <svg viewBox="0 0 24 24" fill="none" className="h-4 w-4 text-slate-400" aria-hidden="true"><path d="m9 5 7 7-7 7" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"/></svg>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
