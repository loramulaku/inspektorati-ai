import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './auth/AuthContext'
import ProtectedRoute from './auth/ProtectedRoute'
import LazyPart from './components/LazyPart'
import { ToastProvider } from './components/Toast'
import Gjurmo from './pages/kerkese/Gjurmo'
import KerkesaForm from './pages/kerkese/KerkesaForm'
import Konfirmim from './pages/kerkese/Konfirmim'
import Landing from './pages/Landing'
import Login from './pages/Login'
import { lazyPage } from './lazyPage'
import { Loading } from './components/ui'

// STEP 37: the staff pages are one chunk of their own (pages/staff.js): a citizen opening the form no longer
// downloads the whole staff app (the first bundle was 965 kB). lazyPage: no Suspense wait.
const staffPage = (name) => lazyPage(() => import('./pages/staff'), { pick: name })
const Audit = staffPage('Audit')
const Kategorite = staffPage('Kategorite')
const Overview = staffPage('Overview')
const Perdoruesit = staffPage('Perdoruesit')
const Titujt = staffPage('Titujt')
const BazatLigjore = staffPage('BazatLigjore')
const Biseda = staffPage('Biseda')
const ListaEmrave = staffPage('ListaEmrave')
const LlojetInspektimit = staffPage('LlojetInspektimit')
const Masat = staffPage('Masat')
const Dashboard = staffPage('Dashboard')
const Caktimi = staffPage('Caktimi')
const Pushimet = staffPage('Pushimet')
const Kalendari = staffPage('Kalendari')
const Inspektoret = staffPage('Inspektoret')
const Evidenca = staffPage('Evidenca')
const RegjistriLendeve = staffPage('RegjistriLendeve')
const Kategorizimi = staffPage('Kategorizimi')
const BazaLigjore = staffPage('BazaLigjore')
const LlojetParashtreses = staffPage('LlojetParashtreses')
const NjoftimetPage = staffPage('NjoftimetPage')
const Procesverbali = staffPage('Procesverbali')
const ShablloniVendimit = staffPage('ShablloniVendimit')
const VendimGjobe = staffPage('VendimGjobe')
// STEP 40: the main flow — Kërkesat e mia → Procesverbalet → Vendimet; the director's finished work
const KerkesatEMia = staffPage('KerkesatEMia')
const ProcesverbaletLista = staffPage('ProcesverbaletLista')
const VendimetLista = staffPage('VendimetLista')
const LegacyRedirect = staffPage('LegacyRedirect')
const DecisionsForRole = staffPage('DecisionsForRole')
const DirectorDecisionRedirect = staffPage('DirectorDecisionRedirect')
const Raporti = staffPage('Raporti')
const RaportiPunes = staffPage('RaportiPunes')
const RaportetDrejtori = staffPage('RaportetDrejtori')
const RaportetEMia = staffPage('RaportetEMia')

// the map page carries MapLibre: loaded only when opened (STEP 32)
const HartaAnkesave = lazyPage(() => import('./pages/harta/HartaAnkesave'), { heavy: /^\/harta\/?$/ })
// the director's learned places (STEP 33): its place picker carries MapLibre too
const VendetEMesuara = lazyPage(() => import('./pages/harta/VendetEMesuara'), { heavy: /^\/harta\/vendet-e-mesuara/ })

function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <ToastProvider>
          <LazyPart fallback={<Loading className="m-auto mt-24" />}>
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
              <Route path="/inspektor/kerkesat" element={<KerkesatEMia />} />
              <Route path="/inspektor/procesverbalet" element={<ProcesverbaletLista />} />
              <Route path="/inspektor/vendimet" element={<VendimetLista />} />
              <Route path="/inspektor/rastet" element={<LegacyRedirect page="kerkesat" />} />
              <Route path="/inspektor/pushimet" element={<Kalendari mine />} />
              <Route path="/inspektor/raportet" element={<RaportetEMia />} />
            </Route>
            <Route element={<ProtectedRoute roles={['drejtor']} />}>
              <Route path="/drejtor" element={<Dashboard role="drejtor" />} />
              <Route path="/drejtor/caktimi" element={<Caktimi />} />
              <Route path="/drejtor/procesverbalet" element={<ProcesverbaletLista director />} />
              <Route path="/drejtor/vendimet" element={<VendimetLista director />} />
              <Route path="/drejtor/vendimet/:id" element={<DirectorDecisionRedirect />} />
              <Route path="/drejtor/anuluara" element={<LegacyRedirect page="anuluara" />} />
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
              <Route path="/procesverbalet" element={<LegacyRedirect page="procesverbalet" />} />
              <Route path="/procesverbal/:id" element={<Procesverbali />} />
              <Route path="/biseda" element={<Biseda />} />
              <Route path="/harta" element={<LazyPart fallback={<Loading className="m-auto mt-24" />}><HartaAnkesave /></LazyPart>} />
            </Route>
            <Route element={<ProtectedRoute roles={['drejtor', 'admin']} />}>
              <Route path="/evidenca" element={<Evidenca />} />
              <Route path="/evidenca/regjistri" element={<RegjistriLendeve />} />
              <Route path="/raporti" element={<Raporti />} />
              <Route path="/raportet" element={<RaportetDrejtori />} />
              <Route path="/llojet-parashtreses" element={<LlojetParashtreses />} />
            </Route>
            <Route element={<ProtectedRoute roles={['inspektor', 'drejtor', 'admin']} />}>
              <Route path="/raportet/:id" element={<RaportiPunes />} />
              <Route path="/vendimet-gjobe" element={<DecisionsForRole />} />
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
          </LazyPart>
        </ToastProvider>
      </BrowserRouter>
    </AuthProvider>
  )
}

export default App
