import { useEffect, useState, type FormEvent } from 'react';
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
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-6">
      <div className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-8 shadow-lg">
        <h1 className="mb-2 text-2xl font-bold text-slate-900">DocuForge AI</h1>
        <p className="mb-6 text-sm text-slate-600">Sign in to continue</p>
        <form onSubmit={handleSubmit} className="space-y-4">
          <label className="block">
            <span className="mb-1 block text-sm font-medium text-slate-700">Email</span>
            <input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 focus:border-blue-500" />
          </label>
          <label className="block">
            <span className="mb-1 block text-sm font-medium text-slate-700">Password</span>
            <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 focus:border-blue-500" />
          </label>
          <button type="submit" disabled={loading} className="w-full rounded-lg bg-blue-600 px-4 py-2 font-semibold text-white hover:bg-blue-700 disabled:opacity-50">
            {loading ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
      </div>
    </div>
  );
}

function Layout() {
  const { logout, user } = useAuth();
  const isAdmin = Boolean(user && ADMIN_ROLES.includes(user.role_name));
  const navItems = [
    { to: '/', label: 'My documents' },
    { to: '/documents/new', label: 'New document' },
    { to: '/templates', label: 'Templates' },
    ...(isAdmin
      ? [
          { to: '/dashboard', label: 'Dashboard' },
          { to: '/users', label: 'Users' },
          { to: '/departments', label: 'Departments' },
          { to: '/settings', label: 'Settings' },
        ]
      : []),
  ];

  return (
    <div className="flex min-h-screen bg-slate-100 text-slate-900">
      <aside className="hidden w-60 shrink-0 bg-slate-900 text-white md:block">
        <div className="px-6 py-5 text-xl font-bold">DocuForge AI</div>
        <nav className="space-y-1 px-3">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end
              className={({ isActive }) => `block rounded-lg px-3 py-2 text-sm font-medium ${isActive ? 'bg-slate-700 text-white' : 'text-slate-300 hover:bg-slate-800'}`}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <div className="min-w-0 flex-1">
        <header className="flex items-center justify-between gap-4 border-b border-slate-200 bg-white px-6 py-3">
          <nav className="flex gap-3 text-sm md:hidden">
            {navItems.slice(0, 2).map((item) => (
              <NavLink key={item.to} to={item.to} end className="font-medium text-slate-700">{item.label}</NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <span className="text-sm text-slate-700">
              {user?.full_name || user?.email} <span className="text-slate-400">· {user?.role_name.replace('_', ' ')}</span>
            </span>
            <button onClick={logout} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50">Logout</button>
          </div>
        </header>
        <main className="p-6">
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
    <div>
      <h2 className="mb-6 text-2xl font-bold">Dashboard</h2>
      {loading ? <div>Loading…</div> : (
        <div className="grid gap-4 md:grid-cols-4">
          {cards.map((card) => (
            <div key={card.label} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-sm text-slate-500">{card.label}</div>
              <div className="mt-4 text-3xl font-bold text-slate-900">{card.value}</div>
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
    <div>
      <h2 className="mb-6 text-2xl font-bold">Users</h2>
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <table className="min-w-full text-left text-sm">
          <thead className="bg-slate-50 text-slate-700"><tr><th className="px-4 py-3">Email</th><th className="px-4 py-3">Role</th><th className="px-4 py-3">Status</th></tr></thead>
          <tbody>{users.map((user) => <tr key={user.id} className="border-t border-slate-200"><td className="px-4 py-3">{user.email}</td><td className="px-4 py-3">{user.role_name}</td><td className="px-4 py-3">{user.is_active ? 'Active' : 'Inactive'}</td></tr>)}</tbody>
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

  return (<div><h2 className="mb-6 text-2xl font-bold">Departments</h2><div className="space-y-3">{departments.map((department) => <div key={department.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"><div className="font-semibold">{department.name}</div><div className="text-sm text-slate-500">{department.code || 'No code'}</div></div>)}</div></div>);
}

function TemplatesPage() {
  const [templates, setTemplates] = useState<Template[]>([]);
  useEffect(() => {
    templatesApi.list().then(setTemplates).catch((error) => toast.error(errorMessage(error, 'Unable to load templates')));
  }, []);

  return (<div><h2 className="mb-6 text-2xl font-bold">Templates</h2><div className="grid gap-4 md:grid-cols-2">{templates.map((template) => <div key={template.id} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"><div className="text-lg font-semibold">{template.name}</div><div className="mt-1 text-sm text-slate-500">{template.code}</div><div className="mt-3 text-sm text-slate-600">{template.description || 'No description'}</div></div>)}</div></div>);
}

function SettingsPage() {
  return (<div><h2 className="mb-6 text-2xl font-bold">Settings</h2><div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm"><p className="text-slate-600">Application settings and upcoming admin configuration will appear here.</p></div></div>);
}

export default App;
