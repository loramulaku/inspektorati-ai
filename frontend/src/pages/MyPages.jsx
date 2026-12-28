import { useTranslation } from 'react-i18next'
import AppShell from '../components/AppShell'
import Njoftimet from './Njoftimet'

/* The own page for the sidebar link "Njoftimet": the existing card, full width. ("Rastet e mia" became
   "Kërkesat e mia", pages/puna/KerkesatEMia.jsx, in STEP 40.) */

export function NjoftimetPage() {
  const { t } = useTranslation()
  return (
    <AppShell section="nav.notifications" title={t('notifications.title')} subtitle={t('notifications.subtitle')}>
      <Njoftimet />
    </AppShell>
  )
}
