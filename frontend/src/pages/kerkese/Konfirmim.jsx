import { Check } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useLocation, useParams } from 'react-router-dom'
import { BackButton } from '../../components/PageHeader'
import PublicHeader from '../../components/PublicHeader'
import { Button } from '../../components/ui'

/* Confirmation after sending the form (Figma 24:99). */
export default function Konfirmim() {
  const { t } = useTranslation()
  const { numri } = useParams()
  const location = useLocation()
  const title = location.state?.lloji === 'ankese' ? t('confirmation.titleAnkese') : t('confirmation.titleKerkese')

  return (
    <div className="flex min-h-screen flex-col bg-page">
      <PublicHeader />
      <main className="flex flex-1 items-center justify-center px-4 py-12">
        <div className="flex w-full max-w-[516px] flex-col items-center gap-4 text-center">
          <div className="self-start">
            <BackButton parent="/" />
          </div>
          <div className="flex h-[72px] w-[72px] items-center justify-center rounded-full bg-success-bg text-success">
            <Check size={30} strokeWidth={2.5} />
          </div>
          <h1 className="mt-2 text-[26px] font-bold text-ink">{title}</h1>
          <p className="text-card-title text-ink-2">{t('confirmation.thanks')}</p>

          <div className="mt-2 flex w-full flex-col items-center gap-1 rounded-card-lg border border-line bg-white px-6 py-5">
            <span className="text-eyebrow font-semibold text-ink-2 uppercase">{t('confirmation.number')}</span>
            <span className="text-[32px] font-bold tracking-[-0.01em] text-primary" data-testid="numri-gjurmimit">
              {numri}
            </span>
            <span className="text-meta text-ink-2">{t('confirmation.keep')}</span>
          </div>

          <div className="w-full rounded-item bg-primary-tint px-5 py-4 text-left">
            <p className="text-body font-bold text-primary">{t('confirmation.next')}</p>
            <p className="mt-1.5 text-body leading-5 text-primary">{t('confirmation.nextText')}</p>
          </div>

          <div className="mt-2 flex flex-wrap justify-center gap-2.5">
            <Button to={`/gjurmo/${numri}`} size="lg">
              {t('confirmation.track')}
            </Button>
            <Button to="/" size="lg" variant="secondary" data-testid="kthehu-kreu">
              {t('confirmation.home')}
            </Button>
          </div>
        </div>
      </main>
    </div>
  )
}
