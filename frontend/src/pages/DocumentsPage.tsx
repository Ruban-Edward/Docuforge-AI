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
    <div className="mx-auto max-w-4xl">
      <div className="flex items-center justify-between">
        <h2 className="text-2xl font-bold">My documents</h2>
        <Link to="/documents/new" className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700">
          New document
        </Link>
      </div>

      {error && <div className="mt-6 rounded-xl border border-red-200 bg-red-50 p-4 text-red-800">{error}</div>}
      {!documents && !error && <div className="mt-6 text-slate-500">Loading…</div>}

      {documents?.length === 0 && (
        <div className="mt-6 rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <p className="text-slate-600">No documents yet.</p>
          <p className="mt-1 text-sm text-slate-500">Paste or upload your task notes and they&apos;ll be turned into a standard document.</p>
        </div>
      )}

      {documents && documents.length > 0 && (
        <ul className="mt-6 divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white">
          {documents.map((doc) => (
            <li key={doc.id}>
              <Link to={`/documents/${doc.id}`} className="flex items-center justify-between gap-4 px-5 py-4 hover:bg-slate-50">
                <div className="min-w-0">
                  <div className="truncate font-medium text-slate-900">{doc.title}</div>
                  <div className="text-sm text-slate-500">
                    {doc.source_type === 'upload' ? 'Uploaded file' : 'Pasted text'} ·{' '}
                    {new Date(doc.created_at).toLocaleString()}
                  </div>
                </div>
                <span className="shrink-0 text-sm text-blue-700">Open →</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
