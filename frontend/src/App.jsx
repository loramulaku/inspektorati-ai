import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth/AuthContext'
import ProtectedRoute from './auth/ProtectedRoute'
import Audit from './pages/admin/Audit'
import Kategorite from './pages/admin/Kategorite'
import Overview from './pages/admin/Overview'
import Perdoruesit from './pages/admin/Perdoruesit'
import Titujt from './pages/admin/Titujt'
import Dashboard from './pages/Dashboard'
import Anuluara from './pages/caktimi/Anuluara'
import Caktimi from './pages/caktimi/Caktimi'
import Pushimet from './pages/caktimi/Pushimet'
import Inspektoret from './pages/caktimi/Inspektoret'
import Kategorizimi from './pages/kategorizim/Kategorizimi'
import BazaLigjore from './pages/ligji/BazaLigjore'
import Gjurmo from './pages/kerkese/Gjurmo'
import KerkesaForm from './pages/kerkese/KerkesaForm'
import Konfirmim from './pages/kerkese/Konfirmim'
import Landing from './pages/Landing'
import Login from './pages/Login'
import { NjoftimetPage, RastetEMiaPage } from './pages/MyPages'

function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          {/* public (citizens have no account) */}
          <Route path="/" element={<Landing />} />
          <Route path="/kerkese" element={<KerkesaForm />} />
          <Route path="/kerkese/konfirmim/:numri" element={<Konfirmim />} />
          <Route path="/gjurmo" element={<Gjurmo />} />
          <Route path="/gjurmo/:numri" element={<Gjurmo />} />
          <Route path="/kycu" element={<Login />} />

          {/* staff, by role */}
          <Route element={<ProtectedRoute roles={['inspektor']} />}>
            <Route path="/inspektor" element={<Dashboard role="inspektor" />} />
            <Route path="/inspektor/rastet" element={<RastetEMiaPage />} />
          </Route>
          <Route element={<ProtectedRoute roles={['drejtor']} />}>
            <Route path="/drejtor" element={<Dashboard role="drejtor" />} />
            <Route path="/drejtor/caktimi" element={<Caktimi />} />
            <Route path="/drejtor/anuluara" element={<Anuluara />} />
            <Route path="/drejtor/pushimet" element={<Pushimet />} />
            <Route path="/drejtor/inspektore" element={<Inspektoret />} />
            <Route path="/drejtor/inspektore/regjistro" element={<Navigate to="/drejtor/inspektore" replace />} />
          </Route>
          <Route element={<ProtectedRoute roles={['inspektor', 'drejtor']} />}>
            <Route path="/kerkesat/:id/kategorizim" element={<Kategorizimi />} />
            <Route path="/baza-ligjore" element={<BazaLigjore />} />
            <Route path="/njoftimet" element={<NjoftimetPage />} />
          </Route>
          <Route element={<ProtectedRoute roles={['admin']} />}>
            <Route path="/admin" element={<Overview />} />
            <Route path="/admin/perdoruesit" element={<Perdoruesit />} />
            <Route path="/admin/titujt" element={<Titujt />} />
            <Route path="/admin/kategorite" element={<Kategorite />} />
            <Route path="/admin/audit" element={<Audit />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}

export default App
