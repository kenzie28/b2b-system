import { Navigate, Route, Routes } from 'react-router-dom'
import AdminLayout from './components/AdminLayout.tsx'
import ProtectedRoute from './components/ProtectedRoute.tsx'
import MasterDetailPage from './masters/MasterDetailPage.tsx'
import MasterFormPage from './masters/MasterFormPage.tsx'
import MasterListPage from './masters/MasterListPage.tsx'
import ChangePasswordPage from './pages/ChangePasswordPage.tsx'
import HomePage from './pages/HomePage.tsx'
import LoginPage from './pages/LoginPage.tsx'

const MASTER_PATHS = ['suppliers', 'customers', 'barang', 'lokasi-stock', 'online-stores']

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/change-password" element={<ChangePasswordPage />} />
      <Route
        element={
          <ProtectedRoute>
            <AdminLayout />
          </ProtectedRoute>
        }
      >
        <Route path="/" element={<HomePage />} />
        {MASTER_PATHS.map((path) => (
          <Route key={`${path}-new`} path={`/${path}/new`} element={<MasterFormPage masterPath={path} />} />
        ))}
        {MASTER_PATHS.map((path) => (
          <Route key={`${path}-detail`} path={`/${path}/:id`} element={<MasterDetailPage masterPath={path} />} />
        ))}
        {MASTER_PATHS.map((path) => (
          <Route key={path} path={`/${path}`} element={<MasterListPage masterPath={path} />} />
        ))}
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
