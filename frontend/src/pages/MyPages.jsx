import { useTranslation } from 'react-i18next'
import AppShell from '../components/AppShell'
import Njoftimet from './Njoftimet'
import RastetEMia from './RastetEMia'

/* Own pages for the sidebar links "Rastet e mia" and "Njoftimet": the existing cards, full width. */

export function RastetEMiaPage() {
  const { t } = useTranslation()
  return (
    <AppShell title={t('myCases.title')}>
      <RastetEMia />
    </AppShell>
  )
}

export function NjoftimetPage() {
  const { t } = useTranslation()
  return (
    <AppShell title={t('notifications.title')}>
      <Njoftimet />
    </AppShell>
  )
}
