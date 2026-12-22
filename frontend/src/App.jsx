import { lazy } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth/AuthContext'
import ProtectedRoute from './auth/ProtectedRoute'
import LazyPart from './components/LazyPart'
import { ToastProvider } from './components/Toast'
import Audit from './pages/admin/Audit'
import Kategorite from './pages/admin/Kategorite'
import Overview from './pages/admin/Overview'
import Perdoruesit from './pages/admin/Perdoruesit'
import Titujt from './pages/admin/Titujt'
import BazatLigjore from './pages/bazat/BazatLigjore'
import Biseda from './pages/biseda/Biseda'
import ListaEmrave from './pages/konfigurimi/ListaEmrave'
import LlojetInspektimit from './pages/konfigurimi/LlojetInspektimit'
import Masat from './pages/konfigurimi/Masat'
import Dashboard from './pages/Dashboard'
import Anuluara from './pages/caktimi/Anuluara'
import Caktimi from './pages/caktimi/Caktimi'
import Pushimet from './pages/caktimi/Pushimet'
import Kalendari from './pages/pushimet/Kalendari'
import Inspektoret from './pages/caktimi/Inspektoret'
import Evidenca from './pages/evidenca/Evidenca'
import Kategorizimi from './pages/kategorizim/Kategorizimi'
import BazaLigjore from './pages/ligji/BazaLigjore'
import LlojetParashtreses from './pages/llojet/LlojetParashtreses'
import Gjurmo from './pages/kerkese/Gjurmo'
import KerkesaForm from './pages/kerkese/KerkesaForm'
import Konfirmim from './pages/kerkese/Konfirmim'
import Landing from './pages/Landing'
import Login from './pages/Login'
import { NjoftimetPage, RastetEMiaPage } from './pages/MyPages'
import Procesverbali from './pages/procesverbal/Procesverbali'
import Procesverbalet from './pages/procesverbal/Procesverbalet'
import ShablloniVendimit from './pages/vendim/ShablloniVendimit'
import VendimGjobe from './pages/vendim/VendimGjobe'
import VendimetGjobe from './pages/vendim/VendimetGjobe'
import Raporti from './pages/raporti/Raporti'
import RaportiPunes from './pages/raportet/Raporti'
import RaportetDrejtori from './pages/raportet/RaportetDrejtori'
import RaportetEMia from './pages/raportet/RaportetEMia'
import { Loading } from './components/ui'

// the map page carries MapLibre: loaded only when opened (STEP 32)
const HartaAnkesave = lazy(() => import('./pages/harta/HartaAnkesave'))
// the director's learned places (STEP 33): its place picker carries MapLibre too
const VendetEMesuara = lazy(() => import('./pages/harta/VendetEMesuara'))

function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <ToastProvider>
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
              <Route path="/inspektor/pushimet" element={<Kalendari mine />} />
              <Route path="/inspektor/raportet" element={<RaportetEMia />} />
            </Route>
            <Route element={<ProtectedRoute roles={['drejtor']} />}>
              <Route path="/drejtor" element={<Dashboard role="drejtor" />} />
              <Route path="/drejtor/caktimi" element={<Caktimi />} />
              <Route path="/drejtor/anuluara" element={<Anuluara />} />
              <Route path="/drejtor/pushimet" element={<Pushimet />} />
              <Route path="/drejtor/pushimet/kalendari" element={<Kalendari />} />
              <Route path="/drejtor/inspektore" element={<Inspektoret />} />
              <Route path="/drejtor/inspektore/regjistro" element={<Navigate to="/drejtor/inspektore" replace />} />
              <Route path="/drejtor/baza-ligjore" element={<BazatLigjore />} />
              <Route path="/harta/vendet-e-mesuara" element={<LazyPart fallback={<Loading className="m-auto mt-24" />}><VendetEMesuara /></LazyPart>} />
            </Route>
            <Route element={<ProtectedRoute roles={['inspektor', 'drejtor']} />}>
              <Route path="/kerkesat/:id/kategorizim" element={<Kategorizimi />} />
              <Route path="/baza-ligjore" element={<BazaLigjore />} />
              <Route path="/njoftimet" element={<NjoftimetPage />} />
              <Route path="/procesverbalet" element={<Procesverbalet />} />
              <Route path="/procesverbal/:id" element={<Procesverbali />} />
              <Route path="/biseda" element={<Biseda />} />
              <Route path="/harta" element={<LazyPart fallback={<Loading className="m-auto mt-24" />}><HartaAnkesave /></LazyPart>} />
            </Route>
            <Route element={<ProtectedRoute roles={['drejtor', 'admin']} />}>
              <Route path="/evidenca" element={<Evidenca />} />
              <Route path="/raporti" element={<Raporti />} />
              <Route path="/raportet" element={<RaportetDrejtori />} />
              <Route path="/llojet-parashtreses" element={<LlojetParashtreses />} />
            </Route>
            <Route element={<ProtectedRoute roles={['inspektor', 'drejtor', 'admin']} />}>
              <Route path="/raportet/:id" element={<RaportiPunes />} />
              <Route path="/vendimet-gjobe" element={<VendimetGjobe />} />
              <Route path="/vendim-gjobe/:id" element={<VendimGjobe />} />
            </Route>
            <Route element={<ProtectedRoute roles={['admin']} />}>
              <Route path="/admin" element={<Overview />} />
              <Route path="/admin/perdoruesit" element={<Perdoruesit />} />
              <Route path="/admin/titujt" element={<Titujt />} />
              <Route path="/admin/kategorite" element={<Kategorite />} />
              <Route path="/admin/audit" element={<Audit />} />
              <Route path="/admin/baza-ligjore" element={<BazatLigjore />} />
              <Route path="/admin/llojet-inspektimit" element={<LlojetInspektimit />} />
              <Route path="/admin/arsyet-devijimit" element={<ListaEmrave key="arsyet" endpoint="/admin/arsyet-devijimit" list="deviationReasons" />} />
              <Route path="/admin/llojet-mostrave" element={<ListaEmrave key="mostrat" endpoint="/admin/llojet-mostrave" list="sampleTypes" />} />
              <Route path="/admin/masat" element={<Masat />} />
              <Route path="/admin/shablloni-vendimit" element={<ShablloniVendimit />} />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </ToastProvider>
      </BrowserRouter>
    </AuthProvider>
  )
}

export default App
