import { useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { Navigate, NavLink, Outlet, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import toast from 'react-hot-toast';
import { adminApi, departmentsApi, errorMessage, templatesApi, usersApi } from './api';
import { ADMIN_ROLES, AuthProvider, useAuth } from './auth';
import DocumentPage from './pages/DocumentPage';
import DocumentsPage from './pages/DocumentsPage';
import NewDocumentPage from './pages/NewDocumentPage';
import type { Department, Stats, Template, User } from './types';

function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<ProtectedRoute />}>
          <Route path="/" element={<Layout />}>
            <Route index element={<DocumentsPage />} />
            <Route path="documents/new" element={<NewDocumentPage />} />
            <Route path="documents/:id" element={<DocumentPage />} />
            <Route path="templates" element={<TemplatesPage />} />
            <Route element={<AdminRoute />}>
              <Route path="dashboard" element={<DashboardPage />} />
              <Route path="users" element={<UsersPage />} />
              <Route path="departments" element={<DepartmentsPage />} />
              <Route path="settings" element={<SettingsPage />} />
            </Route>
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AuthProvider>
  );
}

function ProtectedRoute() {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <div className="flex min-h-screen items-center justify-center text-slate-500">Loading…</div>;
  if (!user) return <Navigate to="/login" replace state={{ from: location }} />;
  return <Outlet />;
}

function AdminRoute() {
  const { user } = useAuth();
  return user && ADMIN_ROLES.includes(user.role_name) ? <Outlet /> : <Navigate to="/" replace />;
}

function BrandMark() {
  return (
    <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-500 text-white shadow-lg shadow-indigo-950/20">
      <svg viewBox="0 0 24 24" fill="none" className="h-5 w-5" aria-hidden="true">
        <path d="M7 3.75h7l3 3v13.5H7a2 2 0 0 1-2-2V5.75a2 2 0 0 1 2-2Z" stroke="currentColor" strokeWidth="1.7" />
        <path d="M14 3.75v4h4M8.5 11h5.5M8.5 14.5h5.5M8.5 18h3" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
      </svg>
    </div>
  );
}

function NavIcon({ name }: { name: string }) {
  const paths: Record<string, ReactNode> = {
    documents: <><path d="M7 3.5h7l3 3v14H7a2 2 0 0 1-2-2v-13a2 2 0 0 1 2-2Z" /><path d="M14 3.5v4h4M8.5 11h5.5M8.5 14.5h5.5" /></>,
    new: <><path d="M12 5v14M5 12h14" /></>,
    templates: <><path d="M5.5 4.5h13v15h-13zM8.5 8h7M8.5 11.5h7M8.5 15h4" /></>,
    dashboard: <><path d="M4.5 13.5h6v6h-6zM13.5 4.5h6v6h-6zM13.5 13.5h6v6h-6zM4.5 4.5h6v6h-6z" /></>,
    users: <><path d="M16 19v-1.5A3.5 3.5 0 0 0 12.5 14h-5A3.5 3.5 0 0 0 4 17.5V19M10 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM17 10.5a3 3 0 0 0-1.2-5.7M17.5 14a3.5 3.5 0 0 1 2.5 3.35V19" /></>,
    departments: <><path d="M4 20V7l8-3 8 3v13M8 20v-5h8v5M8 9h.01M12 9h.01M16 9h.01M8 12h.01M12 12h.01M16 12h.01" /></>,
    settings: <><path d="M12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z" /><path d="M19 13.5v-3l-2-.5-.5-1.2.9-1.8-2.1-2.1-1.8.9-1.2-.5L11.5 3h-3l-.5 2.3-1.2.5-1.8-.9L3 7l.9 1.8-.5 1.2-2 .5v3l2 .5.5 1.2L3 17l2.1 2.1 1.8-.9 1.2.5.5 2.3h3l.8-2.3 1.2-.5 1.8.9L17.5 17l-.9-1.8.5-1.2 1.9-.5Z" /></>,
  };
  return (
    <svg viewBox="0 0 24 24" fill="none" className="h-[18px] w-[18px]" aria-hidden="true">
      <g stroke="currentColor" strokeWidth="1.55" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</g>
    </svg>
  );
}

function LoginPage() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const from = (location.state as { from?: { pathname: string } } | null)?.from?.pathname || '/';

  if (user) return <Navigate to={from} replace />;

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setLoading(true);
    try {
      await login(email, password);
      navigate(from, { replace: true });
    } catch (error) {
      toast.error(errorMessage(error, 'Invalid email or password'));
      setLoading(false);
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-[1fr_440px]">
      <section className="relative hidden overflow-hidden bg-[#111827] p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="absolute inset-0 opacity-30" style={{ backgroundImage: 'radial-gradient(circle at 20% 20%, rgba(129,140,248,.38), transparent 22rem), radial-gradient(circle at 82% 72%, rgba(56,189,248,.16), transparent 20rem)' }} />
        <div className="relative flex items-center gap-3">
          <BrandMark />
          <span className="text-lg font-semibold tracking-tight">DocuForge AI</span>
        </div>
        <div className="relative max-w-xl">
          <div className="mb-5 inline-flex rounded-full border border-white/10 bg-white/[0.06] px-3 py-1 text-xs font-medium text-indigo-100">AI document workspace</div>
          <h1 className="text-5xl font-semibold leading-[1.08] tracking-tight">Turn scattered notes into approved documents.</h1>
          <p className="mt-6 max-w-lg text-lg leading-8 text-slate-300">Map source material to organisational standards, resolve gaps, and generate consistent Word documents with a clear review trail.</p>
        </div>
        <p className="relative text-xs text-slate-400">Secure workspace · Structured output · Human review</p>
      </section>
      <div className="flex min-h-screen items-center justify-center bg-white px-6 py-10">
        <div className="w-full max-w-sm">
          <div className="mb-9 flex items-center gap-3 lg:hidden">
            <BrandMark />
            <span className="text-lg font-semibold text-slate-900">DocuForge AI</span>
          </div>
          <h2 className="text-3xl font-semibold tracking-tight text-slate-950">Welcome back</h2>
          <p className="mt-2 text-sm text-slate-500">Sign in to access your document workspace.</p>
          <form onSubmit={handleSubmit} className="mt-8 space-y-5">
            <label className="block">
              <span className="mb-2 block text-sm font-medium text-slate-700">Email address</span>
              <input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@organisation.com" className="field w-full rounded-lg px-3.5 py-3 text-sm" />
            </label>
            <label className="block">
              <span className="mb-2 block text-sm font-medium text-slate-700">Password</span>
              <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Enter your password" className="field w-full rounded-lg px-3.5 py-3 text-sm" />
            </label>
            <button type="submit" disabled={loading} className="primary-button h-11 w-full px-4 text-sm disabled:cursor-not-allowed disabled:opacity-50">
              {loading ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}

function Layout() {
  const { logout, user } = useAuth();
  const isAdmin = Boolean(user && ADMIN_ROLES.includes(user.role_name));
  const navItems = [
    { to: '/', label: 'My documents', icon: 'documents' },
    { to: '/documents/new', label: 'New document', icon: 'new' },
    { to: '/templates', label: 'Templates', icon: 'templates' },
    ...(isAdmin
      ? [
          { to: '/dashboard', label: 'Dashboard', icon: 'dashboard' },
          { to: '/users', label: 'Users', icon: 'users' },
          { to: '/departments', label: 'Departments', icon: 'departments' },
          { to: '/settings', label: 'Settings', icon: 'settings' },
        ]
      : []),
  ];

  return (
    <div className="flex min-h-screen text-slate-900">
      <aside className="fixed inset-y-0 left-0 hidden w-[248px] shrink-0 flex-col border-r border-white/[0.06] bg-[#111827] text-white md:flex">
        <div className="flex h-[72px] items-center gap-3 px-5">
          <BrandMark />
          <div>
            <div className="text-[15px] font-semibold tracking-tight">DocuForge AI</div>
            <div className="text-[10px] font-medium uppercase tracking-[0.16em] text-slate-500">Document workspace</div>
          </div>
        </div>
        <nav className="flex-1 space-y-1 px-3 pt-4">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end
              className={({ isActive }) => `flex h-10 items-center gap-3 rounded-lg px-3 text-sm font-medium ${isActive ? 'bg-indigo-500 text-white shadow-lg shadow-indigo-950/20' : 'text-slate-400 hover:bg-white/[0.05] hover:text-slate-100'}`}
            >
              <NavIcon name={item.icon} />
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="m-3 rounded-xl border border-white/[0.07] bg-white/[0.035] p-3">
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-400/15 text-xs font-semibold text-indigo-200">
              {(user?.full_name || user?.email || 'U').charAt(0).toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <div className="truncate text-xs font-semibold text-slate-200">{user?.full_name || user?.email}</div>
              <div className="truncate text-[11px] capitalize text-slate-500">{user?.role_name.replace('_', ' ')}</div>
            </div>
          </div>
        </div>
      </aside>
      <div className="min-w-0 flex-1 md:pl-[248px]">
        <header className="sticky top-0 z-20 flex h-[72px] items-center justify-between gap-4 border-b border-slate-200/80 bg-white/90 px-5 backdrop-blur md:px-8">
          <div className="flex items-center gap-3 md:hidden">
            <BrandMark />
            <span className="text-sm font-semibold text-slate-900">DocuForge AI</span>
          </div>
          <div className="hidden items-center gap-2 text-sm text-slate-500 md:flex">
            <span>Workspace</span>
            <span className="text-slate-300">/</span>
            <span className="font-medium text-slate-700">Documents</span>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <button onClick={logout} className="secondary-button h-9 px-3 text-xs">
              <svg viewBox="0 0 24 24" fill="none" className="mr-2 h-4 w-4" aria-hidden="true"><path d="M10 5H5v14h5M14 8l4 4-4 4M8 12h10" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"/></svg>
              Sign out
            </button>
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1440px] px-5 py-7 md:px-8 md:py-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

function DashboardPage() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    adminApi
      .stats()
      .then(setStats)
      .catch((error) => toast.error(errorMessage(error, 'Unable to load stats')))
      .finally(() => setLoading(false));
  }, []);

  const cards = [
    { label: 'Users', value: stats?.total_users ?? 0 },
    { label: 'Templates', value: stats?.total_templates ?? 0 },
    { label: 'Documents', value: stats?.total_documents ?? 0 },
    { label: 'Departments', value: stats?.total_departments ?? 0 },
  ];

  return (
    <div className="mx-auto max-w-6xl">
      <div>
        <p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-600">Administration</p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">Dashboard</h1>
      </div>
      {loading ? <div className="mt-7 text-sm text-slate-500">Loading workspace metrics…</div> : (
        <div className="mt-7 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {cards.map((card, index) => (
            <div key={card.label} className="surface rounded-xl p-5">
              <div className="flex items-center justify-between">
                <div className="text-xs font-semibold uppercase tracking-[0.12em] text-slate-400">{card.label}</div>
                <div className={`h-2 w-2 rounded-full ${index === 2 ? 'bg-indigo-500' : 'bg-slate-300'}`} />
              </div>
              <div className="mt-5 text-3xl font-semibold tracking-tight text-slate-950">{card.value}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function UsersPage() {
  const [users, setUsers] = useState<User[]>([]);
  useEffect(() => {
    usersApi.list().then(setUsers).catch((error) => toast.error(errorMessage(error, 'Unable to load users')));
  }, []);

  return (
    <div className="mx-auto max-w-6xl">
      <div><p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-600">Administration</p><h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">Users</h1></div>
      <div className="surface mt-7 overflow-hidden rounded-xl">
        <table className="min-w-full text-left text-sm">
          <thead className="border-b border-slate-100 bg-slate-50/70 text-[11px] uppercase tracking-[0.12em] text-slate-400"><tr><th className="px-5 py-3">Email</th><th className="px-5 py-3">Role</th><th className="px-5 py-3">Status</th></tr></thead>
          <tbody>{users.map((user) => <tr key={user.id} className="border-t border-slate-100 first:border-0 hover:bg-slate-50/60"><td className="px-5 py-4 font-medium text-slate-800">{user.email}</td><td className="px-5 py-4 text-slate-500">{user.role_name.replace('_', ' ')}</td><td className="px-5 py-4"><span className={`inline-flex rounded-full px-2 py-1 text-xs font-medium ${user.is_active ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-500'}`}>{user.is_active ? 'Active' : 'Inactive'}</span></td></tr>)}</tbody>
        </table>
      </div>
    </div>
  );
}

function DepartmentsPage() {
  const [departments, setDepartments] = useState<Department[]>([]);
  useEffect(() => {
    departmentsApi.list().then(setDepartments).catch((error) => toast.error(errorMessage(error, 'Unable to load departments')));
  }, []);

  return (<div className="mx-auto max-w-6xl"><div><p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-600">Administration</p><h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">Departments</h1></div><div className="mt-7 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{departments.map((department) => <div key={department.id} className="surface rounded-xl p-5"><div className="text-sm font-semibold text-slate-900">{department.name}</div><div className="mt-1 text-xs text-slate-400">{department.code || 'No code'}</div></div>)}</div></div>);
}

function TemplatesPage() {
  const [templates, setTemplates] = useState<Template[]>([]);
  useEffect(() => {
    templatesApi.list().then(setTemplates).catch((error) => toast.error(errorMessage(error, 'Unable to load templates')));
  }, []);

  return (<div className="mx-auto max-w-6xl"><div><p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-600">Library</p><h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">Templates</h1><p className="mt-1 text-sm text-slate-500">Approved document structures available to the workspace.</p></div><div className="mt-7 grid gap-4 md:grid-cols-2">{templates.map((template) => <div key={template.id} className="surface rounded-xl p-5"><div className="flex items-start justify-between gap-3"><div className="text-base font-semibold text-slate-900">{template.name}</div><span className="rounded-full bg-indigo-50 px-2 py-1 text-[10px] font-semibold uppercase tracking-wide text-indigo-700">{template.category || 'Standard'}</span></div><div className="mt-1 text-xs font-medium text-slate-400">{template.code}</div><div className="mt-4 border-t border-slate-100 pt-3 text-sm leading-6 text-slate-600">{template.description || 'No description'}</div></div>)}</div></div>);
}

function SettingsPage() {
  return (<div className="mx-auto max-w-6xl"><div><p className="text-xs font-semibold uppercase tracking-[0.16em] text-indigo-600">Administration</p><h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">Settings</h1></div><div className="surface mt-7 rounded-xl p-6"><h2 className="text-sm font-semibold text-slate-900">Application configuration</h2><p className="mt-2 text-sm text-slate-500">Application settings and upcoming admin configuration will appear here.</p></div></div>);
}

export default App;
