import { Navigate, Route, Routes } from 'react-router-dom'
import AdminLayout from './components/AdminLayout.tsx'
import ProtectedRoute from './components/ProtectedRoute.tsx'
import MasterDetailPage from './masters/MasterDetailPage.tsx'
import MasterFormPage from './masters/MasterFormPage.tsx'
import MasterListPage from './masters/MasterListPage.tsx'
import ChangePasswordPage from './pages/ChangePasswordPage.tsx'
import SettingsPage from './pages/SettingsPage.tsx'
import HomePage from './pages/HomePage.tsx'
import LoginPage from './pages/LoginPage.tsx'
import PurchaseDetailPage from './purchasing/PurchaseDetailPage.tsx'
import PurchaseFormPage from './purchasing/PurchaseFormPage.tsx'
import PurchaseListPage from './purchasing/PurchaseListPage.tsx'
import SaranPage from './purchasing/SaranPage.tsx'
import { PurchaseReturDetailPage, PurchaseReturFormPage, PurchaseReturListPage } from './retur/PurchaseReturPages.tsx'
import { ReturDetailPage, ReturFormPage, ReturListPage } from './retur/ReturPages.tsx'
import { KonsinyasiDetailPage, KonsinyasiFormPage, KonsinyasiListPage } from './sales/KonsinyasiPages.tsx'
import OrderDetailPage from './sales/OrderDetailPage.tsx'
import { OrderDitolakDetailPage, OrderDitolakListPage } from './sales/OrderDitolakPages.tsx'
import OrderListPage from './sales/OrderListPage.tsx'
import PrintPage from './sales/PrintPage.tsx'
import WorkOrderPage from './sales/WorkOrderPage.tsx'
import BarcodeGandaPage from './gudang/BarcodeGandaPage.tsx'
import BelumDiRakPage from './gudang/BelumDiRakPage.tsx'
import CetakBarcodePage from './gudang/CetakBarcodePage.tsx'
import DenahPage from './gudang/denah/DenahPage.tsx'
import LabelPrintPage from './gudang/LabelPrintPage.tsx'
import PindahPage from './gudang/PindahPage.tsx'
import StockLokasiPage from './gudang/StockLokasiPage.tsx'
import OpnameGate from './opname/OpnameGate.tsx'
import TugasOpnamePage from './opname/TugasOpnamePage.tsx'
import SystemControlsPage from './system/SystemControlsPage.tsx'

const MASTER_PATHS = ['suppliers', 'customers', 'barang', 'lokasi-stock', 'konsinyasi-lokasi', 'online-stores']

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/change-password" element={<ChangePasswordPage />} />
      <Route
        path="/work-orders/:id/print"
        element={
          <ProtectedRoute>
            <PrintPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/barcode-label/:id"
        element={
          <ProtectedRoute>
            <LabelPrintPage />
          </ProtectedRoute>
        }
      />
      <Route
        element={
          <ProtectedRoute>
            <AdminLayout />
          </ProtectedRoute>
        }
      >
        <Route path="/" element={<HomePage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/orders" element={<OrderListPage />} />
        <Route path="/sales-orders" element={<OrderListPage key="SO" fixedType="SO" />} />
        <Route path="/konsinyasi-orders" element={<OrderListPage key="KO" fixedType="KO" />} />
        <Route path="/transfer-orders" element={<OrderListPage key="TO" fixedType="TO" />} />
        <Route path="/online-orders" element={<OrderListPage key="OO" fixedType="OO" />} />
        <Route path="/orders/:id" element={<OrderDetailPage />} />
        <Route path="/work-orders/:id" element={<WorkOrderPage />} />
        <Route path="/order-ditolak" element={<OrderDitolakListPage />} />
        <Route path="/order-ditolak/:id" element={<OrderDitolakDetailPage />} />
        <Route path="/purchase-orders" element={<PurchaseListPage />} />
        <Route path="/saran-purchase-order" element={<SaranPage />} />
        <Route path="/purchase-orders/new" element={<PurchaseFormPage />} />
        <Route path="/purchase-orders/:id/edit" element={<PurchaseFormPage />} />
        <Route path="/purchase-orders/:id" element={<PurchaseDetailPage />} />
        <Route path="/retur" element={<ReturListPage />} />
        <Route path="/retur/new" element={<ReturFormPage />} />
        <Route path="/retur/:id" element={<ReturDetailPage />} />
        <Route path="/retur-pembelian" element={<PurchaseReturListPage />} />
        <Route path="/retur-pembelian/new" element={<PurchaseReturFormPage />} />
        <Route path="/retur-pembelian/:id" element={<PurchaseReturDetailPage />} />
        <Route path="/pindah-barang" element={<PindahPage />} />
        <Route path="/belum-di-rak" element={<BelumDiRakPage />} />
        <Route path="/stock-per-lokasi" element={<StockLokasiPage />} />
        <Route path="/denah-gudang" element={<DenahPage />} />
        <Route path="/cetak-barcode" element={<CetakBarcodePage />} />
        <Route path="/cetak-barcode/:id" element={<CetakBarcodePage />} />
        <Route path="/barcode-ganda" element={<BarcodeGandaPage />} />
        <Route
          path="/opname/tugas"
          element={
            <OpnameGate>
              <TugasOpnamePage />
            </OpnameGate>
          }
        />
        <Route path="/opname" element={<Navigate to="/opname/tugas" replace />} />
        <Route path="/system-controls" element={<SystemControlsPage />} />
        <Route path="/konsinyasi-penjualan" element={<KonsinyasiListPage />} />
        <Route path="/konsinyasi-penjualan/new" element={<KonsinyasiFormPage />} />
        <Route path="/konsinyasi-penjualan/:id" element={<KonsinyasiDetailPage />} />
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
