import { useState } from 'react'
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Check,
  Eye,
  EyeOff,
  LockKeyhole,
  LoaderCircle,
  Mail,
  Phone,
  ShieldCheck,
  UserRound,
} from 'lucide-react'
import { usePublicPreferences } from './PublicPreferencesContext.js'
import BrandLogo from './BrandLogo.jsx'
import { isPhoneNumberInput, normalizePublicPhoneNumber } from './phoneNumber.js'
import { evaluatePasswordStrength } from './passwordStrength.js'

function AuthBrandLogo() {
  const { theme } = usePublicPreferences()
  return <BrandLogo className="auth-brand-logo" surface={theme === 'dark' ? 'green' : 'light'} />
}

function SocialSignInNotice() {
  const { t } = usePublicPreferences()

  return (
    <div className="auth-social-options" aria-label={t('External sign-in providers')}>
      <p role="status">{t('Social sign-in is unavailable until provider credentials and verified backend callbacks are configured.')}</p>
    </div>
  )
}

function LegalPage({ page, onNavigate }) {
  const { t } = usePublicPreferences()
  const isPrivacy = page === 'privacy'
  return (
    <section className="public-section auth-legal-page">
      <AuthBrandLogo />
      <button className="public-text-link" onClick={() => onNavigate('/register')} type="button">
        <ArrowLeft size={15} /> {t('Back to registration')}
      </button>
      <span className="public-eyebrow">{t('CUSTOMER ACCOUNT')}</span>
      <h1>{t(isPrivacy ? 'Privacy notice' : 'Terms of use')}</h1>
      {isPrivacy ? (
        <div className="auth-legal-copy">
          <p>{t('Customer accounts store your name, unique username, phone number, email, city, and a secure password hash. Phone and email verification are not required for registration or login.')}</p>
          <p>{t('When you use HUBIYE, the system may also store your login sessions, product scans, saved products, and reports you submit. Government staff with authorized access may review reports and security audit events.')}</p>
          <p>{t('Passwords are never stored in plaintext. Use an email address you control and choose a password that is difficult to guess.')}</p>
          <p>{t('The application does not currently provide self-service account deletion, password recovery, or an email/phone change flow. Contact HUBIYE support for account requests.')}</p>
        </div>
      ) : (
        <div className="auth-legal-copy">
          <p>{t('Use your customer account only for your own activity. Keep your password private, and report product concerns truthfully.')}</p>
          <p>{t('HUBIYE product verification reflects the government records available when a QR code is checked. A database result cannot by itself prove the physical package is authentic, safe, or untampered.')}</p>
          <p>{t('Customer registration requires an email address and phone number. No additional verification step is required.')}</p>
          <p>{t('Registration records that you accepted these terms and the privacy notice in the existing security audit log.')}</p>
        </div>
      )}
      <button className="public-button" onClick={() => onNavigate('/register')} type="button">{t('Continue to registration')} <ArrowRight size={16} /></button>
    </section>
  )
}

export default function CustomerAuthPages({
  page,
  onLogin,
  onRegister,
  onNavigate,
}) {
  const { t } = usePublicPreferences()
  const [busy, setBusy] = useState(false)
  const [formError, setFormError] = useState('')
  const [login, setLogin] = useState({ identifier: '', password: '', remember_me: false })
  const [showLoginPassword, setShowLoginPassword] = useState(false)
  const [register, setRegister] = useState({
    full_name: '',
    email: '',
    phone_number: '',
    password: '',
    confirm_password: '',
    terms_accepted: false,
    privacy_accepted: false,
    remember_me: false,
  })
  const [showRegisterPassword, setShowRegisterPassword] = useState(false)
  const [showConfirmPassword, setShowConfirmPassword] = useState(false)
  const strength = evaluatePasswordStrength(register.password)

  async function submitLogin(event) {
    event.preventDefault()
    setBusy(true)
    setFormError('')
    try {
      const identifier = login.identifier.trim()
      const phoneNumber = isPhoneNumberInput(identifier)
        ? normalizePublicPhoneNumber(identifier)
        : null
      await onLogin(phoneNumber
        ? { phone_number: phoneNumber, password: login.password, remember_me: login.remember_me }
        : { ...login, identifier })
    } catch (error) {
      setFormError(t(error.message))
    } finally {
      setBusy(false)
    }
  }

  async function submitRegistration(event) {
    event.preventDefault()
    setFormError('')
    let phoneNumber
    const emailAddress = register.email.trim()
    if (!emailAddress) {
      setFormError(t('Enter your email address.'))
      return
    }
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(emailAddress)) {
      setFormError(t('Enter a valid email address.'))
      return
    }
    try {
      phoneNumber = normalizePublicPhoneNumber(register.phone_number)
    } catch (error) {
      setFormError(t(error.message))
      return
    }
    if (register.password !== register.confirm_password) {
      setFormError(t('The passwords do not match.'))
      return
    }
    if (register.password.length < 8) {
      setFormError(t('Use at least 8 characters.'))
      return
    }
    if (!strength.requirements.find((item) => item.key === 'Not common or easily guessed').met) {
      setFormError(t('Choose a password that is not common or easily guessed.'))
      return
    }
    setBusy(true)
    try {
      const { remember_me: rememberMe } = register
      await onRegister({
        full_name: register.full_name.trim(),
        email: emailAddress.toLowerCase() || null,
        phone_number: phoneNumber,
        password: register.password,
        confirm_password: register.confirm_password,
        terms_accepted: register.terms_accepted,
        privacy_accepted: register.privacy_accepted,
        remember_me: rememberMe,
      })
    } catch (error) {
      setFormError(t(error.message))
    } finally {
      setBusy(false)
    }
  }

  if (page === 'terms' || page === 'privacy') {
    return <LegalPage onNavigate={onNavigate} page={page} />
  }

  if (page === 'register') {
    return (
      <section className="auth-page">
        <div className="auth-aside">
          <AuthBrandLogo />
          <span className="public-eyebrow">{t('JOIN HUBIYE PRO')}</span>
          <h1>{t('Create your')}<br /><span>{t('customer account.')}</span></h1>
          <p>{t('Create an account with your email address and phone number to save approved products, review scans, and contact the government team.')}</p>
          <div className="auth-aside-note"><ShieldCheck size={19} /> {t('Both contact methods are required.')}</div>
        </div>
        <form className="public-form-card register-card" onSubmit={submitRegistration}>
          <span className="public-eyebrow">{t('CREATE ACCOUNT')}</span>
          <h2>{t('Customer registration')}</h2>
          <p>{t('Enter your contact details and choose a strong password. Phone verification is not required.')}</p>
          <label>
            <span>{t('Full name')}</span>
            <div className="form-input-icon"><UserRound size={17} /><input autoComplete="name" minLength="2" onChange={(event) => setRegister({ ...register, full_name: event.target.value })} required value={register.full_name} /></div>
          </label>
          <label>
            <span>{t('Email address')}</span>
            <div className="form-input-icon"><Mail size={17} /><input autoComplete="email" onChange={(event) => setRegister({ ...register, email: event.target.value })} required type="email" value={register.email} /></div>
          </label>
          <label>
            <span>{t('Phone number')}</span>
            <div className="form-input-icon"><Phone size={17} /><input autoComplete="tel" inputMode="tel" onChange={(event) => setRegister({ ...register, phone_number: event.target.value })} placeholder="634083927 or +252634083927" required type="tel" value={register.phone_number} /></div>
            <small>{t('Enter 9 local digits or include the +252 country code. Spaces and hyphens are okay.')}</small>
          </label>
          <label>
            <span>{t('Password')}</span>
            <div className="form-input-icon password-input"><LockKeyhole size={17} /><input autoComplete="new-password" minLength="8" onChange={(event) => setRegister({ ...register, password: event.target.value })} required type={showRegisterPassword ? 'text' : 'password'} value={register.password} /><button aria-label={t(showRegisterPassword ? 'Hide password' : 'Show password')} onClick={() => setShowRegisterPassword((shown) => !shown)} type="button">{showRegisterPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>
            <div className={`password-strength strength-${strength.score}`} role="meter" aria-valuemin="0" aria-valuemax="4" aria-valuenow={strength.score} aria-label={t('Password strength')}>
              <span><i /></span><strong>{t(strength.label)}</strong>
            </div>
            <ul className="password-requirements" aria-label={t('Password requirements')}>
              {strength.requirements.map((requirement) => (
                <li className={requirement.met ? 'requirement-met' : ''} key={requirement.key}>
                  <Check aria-hidden="true" size={14} /> {t(requirement.key)}
                </li>
              ))}
            </ul>
            {strength.message && <small className="password-strength-message">{t(strength.message)}</small>}
          </label>
          <label>
            <span>{t('Confirm password')}</span>
            <div className="form-input-icon password-input"><LockKeyhole size={17} /><input autoComplete="new-password" minLength="8" onChange={(event) => setRegister({ ...register, confirm_password: event.target.value })} required type={showConfirmPassword ? 'text' : 'password'} value={register.confirm_password} /><button aria-label={t(showConfirmPassword ? 'Hide confirmation password' : 'Show confirmation password')} onClick={() => setShowConfirmPassword((shown) => !shown)} type="button">{showConfirmPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>
          </label>
          <label className="auth-consent">
            <input checked={register.terms_accepted} onChange={(event) => setRegister({ ...register, terms_accepted: event.target.checked })} required type="checkbox" />
            <span>{t('I accept the')} <a href="/terms" rel="noreferrer" target="_blank">{t('Terms of Use')}</a>.</span>
          </label>
          <label className="auth-consent">
            <input checked={register.privacy_accepted} onChange={(event) => setRegister({ ...register, privacy_accepted: event.target.checked })} required type="checkbox" />
            <span>{t('I have read the')} <a href="/privacy" rel="noreferrer" target="_blank">{t('Privacy Notice')}</a>.</span>
          </label>
          {formError && <p className="form-error" role="alert"><AlertCircle size={14} /> {formError}</p>}
          <button aria-busy={busy} className="public-button public-form-submit" disabled={busy} type="submit">{busy ? <><LoaderCircle className="spin" size={17} /> {t('Please wait…')}</> : <>{t('Create account').toUpperCase()} <ArrowRight size={17} /></>}</button>
          <SocialSignInNotice />
          <p className="form-switch">{t('Already registered?')} <button onClick={() => onNavigate('/login')} type="button">{t('Sign in')}</button></p>
        </form>
      </section>
    )
  }

  return (
    <section className="auth-page">
      <div className="auth-aside">
        <AuthBrandLogo />
        <span className="public-eyebrow">{t('CUSTOMER ACCOUNT')}</span>
        <h1>{t('Stay informed.')}<br /><span>{t('Choose with confidence.')}</span></h1>
        <p>{t('Sign in to save products, review your account, and report a product concern.')}</p>
        <div className="auth-aside-note"><ShieldCheck size={19} /> {t('Customer accounts cannot access government administration.')}</div>
      </div>
      <form className="public-form-card" onSubmit={submitLogin}>
        <span className="public-eyebrow">{t('WELCOME BACK')}</span>
        <h2>{t('Customer login')}</h2>
        <p>{t('Sign in with the username, phone number, or email address on your account.')}</p>
        <label>
          <span>{t('Username, email, or phone number')}</span>
          <div className="form-input-icon"><Mail size={17} /><input autoComplete="username" onChange={(event) => setLogin({ ...login, identifier: event.target.value })} placeholder={t('Username, email, 9-digit phone, or +252…')} required value={login.identifier} /></div>
        </label>
        <label>
          <span>{t('Password')}</span>
          <div className="form-input-icon password-input"><LockKeyhole size={17} /><input autoComplete="current-password" onChange={(event) => setLogin({ ...login, password: event.target.value })} required type={showLoginPassword ? 'text' : 'password'} value={login.password} /><button aria-label={t(showLoginPassword ? 'Hide password' : 'Show password')} onClick={() => setShowLoginPassword((shown) => !shown)} type="button">{showLoginPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>
        </label>
        <div className="auth-form-options">
          <label className="auth-consent"><input checked={login.remember_me} onChange={(event) => setLogin({ ...login, remember_me: event.target.checked })} type="checkbox" /><span>{t('Remember me on this device')}</span></label>
          <span className="auth-recovery-note">{t('Contact HUBIYE support if you cannot access your account.')}</span>
        </div>
        {formError && <p className="form-error" role="alert"><AlertCircle size={14} /> {formError}</p>}
        <button aria-busy={busy} className="public-button public-form-submit" disabled={busy} type="submit">
          {busy ? <><LoaderCircle className="spin" size={17} /> {t('Signing in…')}</> : <>{t('Sign in')} <ArrowRight size={17} /></>}
        </button>
        <SocialSignInNotice />
        <p className="form-switch">{t('New to HUBIYE?')} <button onClick={() => onNavigate('/register')} type="button">{t('Create a new account')}</button></p>
      </form>
    </section>
  )
}
