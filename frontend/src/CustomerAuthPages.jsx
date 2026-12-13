import { useEffect, useState } from 'react'
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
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

function AuthBrandLogo() {
  const { theme } = usePublicPreferences()
  return <BrandLogo className="auth-brand-logo" surface={theme === 'dark' ? 'green' : 'light'} />
}

function passwordStrength(password, t) {
  if (!password) return { score: 0, label: t('Enter a password') }
  const score = [
    password.length >= 10,
    /[a-z]/.test(password) && /[A-Z]/.test(password),
    /\d/.test(password),
    /[^A-Za-z0-9]/.test(password),
  ].filter(Boolean).length
  const labels = ['Weak', 'Fair', 'Good', 'Strong'].map(t)
  return { score, label: labels[score - 1] || 'Weak' }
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
          <p>{t('Customer accounts store your name, unique username, phone number, verified email, city, and a password hash. Phone numbers are not marked verified during registration.')}</p>
          <p>{t('When you use HUBIYE, the system may also store your login sessions, product scans, saved products, and reports you submit. Government staff with authorized access may review reports and security audit events.')}</p>
          <p>{t('Email addresses must be verified before a customer can sign in. Passwords and one-time codes are not stored in plaintext. Do not use an email address you do not control.')}</p>
          <p>{t('The application does not currently provide self-service account deletion or an email/phone change verification flow. Contact HUBIYE support for account requests.')}</p>
        </div>
      ) : (
        <div className="auth-legal-copy">
          <p>{t('Use your customer account only for your own activity. Keep your password and verification codes private, and report product concerns truthfully.')}</p>
          <p>{t('HUBIYE product verification reflects the government records available when a QR code is checked. A database result cannot by itself prove the physical package is authentic, safe, or untampered.')}</p>
          <p>{t('Customer registration requires an email address and phone number. Phone numbers are not marked verified unless a verification flow is completed.')}</p>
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
  onEmailVerificationRequired,
  onEmailVerificationResend,
  onEmailVerificationVerify,
  onVerificationEmailChange,
  onRequestPasswordReset,
  onRegister,
  onResetPassword,
  onNavigate,
  verificationEmail,
  verificationResendAfterSeconds = 0,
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
    sms_notifications: false,
    remember_me: false,
  })
  const [showRegisterPassword, setShowRegisterPassword] = useState(false)
  const [showConfirmPassword, setShowConfirmPassword] = useState(false)
  const [passwordResetIdentifier, setPasswordResetIdentifier] = useState('')
  const [passwordResetOtp, setPasswordResetOtp] = useState('')
  const [passwordResetPassword, setPasswordResetPassword] = useState('')
  const [passwordResetConfirm, setPasswordResetConfirm] = useState('')
  const [passwordResetMessage, setPasswordResetMessage] = useState('')
  const [emailVerificationCode, setEmailVerificationCode] = useState('')
  const [emailVerificationMessage, setEmailVerificationMessage] = useState('')
  const [emailVerified, setEmailVerified] = useState(false)
  const [resendSeconds, setResendSeconds] = useState(verificationResendAfterSeconds)

  useEffect(() => {
    if (page !== 'verifyEmail' || resendSeconds <= 0) return undefined
    const timer = window.setTimeout(() => setResendSeconds((seconds) => Math.max(0, seconds - 1)), 1000)
    return () => window.clearTimeout(timer)
  }, [page, resendSeconds])

  const strength = passwordStrength(register.password, t)

  async function submitLogin(event) {
    event.preventDefault()
    setBusy(true)
    setFormError('')
    try {
      await onLogin({ ...login, identifier: login.identifier.trim() })
    } catch (error) {
      if (error.message === 'Email verification is required before you can sign in.') {
        setFormError('')
        onEmailVerificationRequired(login.identifier.trim())
      } else {
        setFormError(t(error.message))
      }
    } finally {
      setBusy(false)
    }
  }

  async function submitEmailVerification(event) {
    event.preventDefault()
    setBusy(true)
    setFormError('')
    setEmailVerificationMessage('')
    try {
      const result = await onEmailVerificationVerify({
        email: verificationEmail.trim().toLowerCase(),
        otp_code: emailVerificationCode,
      })
      setEmailVerified(true)
      setEmailVerificationMessage(t(result.message))
    } catch (error) {
      setFormError(t(error.message))
    } finally {
      setBusy(false)
    }
  }

  async function resendEmailVerification() {
    setBusy(true)
    setFormError('')
    setEmailVerificationMessage('')
    try {
      const result = await onEmailVerificationResend(verificationEmail.trim().toLowerCase())
      setEmailVerificationMessage(t(result.message))
      setResendSeconds(result.resend_after_seconds)
    } catch (error) {
      setFormError(t(error.message))
    } finally {
      setBusy(false)
    }
  }

  async function submitRegistration(event) {
    event.preventDefault()
    setFormError('')
    const phoneNumber = register.phone_number.trim()
    const emailAddress = register.email.trim()
    if (!emailAddress) {
      setFormError(t('Enter your email address.'))
      return
    }
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(emailAddress)) {
      setFormError(t('Enter a valid email address.'))
      return
    }
    if (!phoneNumber) {
      setFormError(t('Enter your phone number.'))
      return
    }
    if (!/^\+[1-9]\d{7,14}$/.test(phoneNumber)) {
      setFormError(t('Enter a phone number in international E.164 format, such as +252XXXXXXXXX.'))
      return
    }
    if (register.password !== register.confirm_password) {
      setFormError(t('The passwords do not match.'))
      return
    }
    if (
      register.password.length < 12
      || !/[a-z]/.test(register.password)
      || !/[A-Z]/.test(register.password)
      || !/\d/.test(register.password)
      || !/[^A-Za-z0-9]/.test(register.password)
    ) {
      setFormError(t('Use at least 12 characters with uppercase and lowercase letters, a number, and a symbol.'))
      return
    }
    setBusy(true)
    try {
      const { remember_me: rememberMe } = register
      await onRegister({
        full_name: register.full_name.trim(),
        email: emailAddress.toLowerCase() || null,
        phone_number: phoneNumber || null,
        password: register.password,
        confirm_password: register.confirm_password,
        terms_accepted: register.terms_accepted,
        privacy_accepted: register.privacy_accepted,
        sms_notifications: register.sms_notifications,
        remember_me: rememberMe,
      })
    } catch (error) {
      setFormError(t(error.message))
    } finally {
      setBusy(false)
    }
  }

  async function submitPasswordResetRequest(event) {
    event.preventDefault()
    setBusy(true)
    setFormError('')
    setPasswordResetMessage('')
    try {
      const result = await onRequestPasswordReset(passwordResetIdentifier)
      setPasswordResetMessage(t(result.message))
    } catch (error) {
      setFormError(t(error.message))
    } finally {
      setBusy(false)
    }
  }

  async function submitPasswordResetConfirm(event) {
    event.preventDefault()
    setBusy(true)
    setFormError('')
    setPasswordResetMessage('')
    if (passwordResetPassword !== passwordResetConfirm) {
      setBusy(false)
      setFormError(t('The passwords do not match.'))
      return
    }
    try {
      const result = await onResetPassword({
        identifier: passwordResetIdentifier.trim(),
        otp_code: passwordResetOtp,
        new_password: passwordResetPassword,
        confirm_password: passwordResetConfirm,
      })
      setPasswordResetMessage(t(result.message))
    } catch (error) {
      setFormError(t(error.message))
    } finally {
      setBusy(false)
    }
  }

  if (page === 'forgotPassword') {
    return (
      <section className="auth-page">
        <div className="auth-aside">
          <AuthBrandLogo />
          <span className="public-eyebrow">{t('CUSTOMER ACCOUNT')}</span>
          <h1>{t('Password recovery')}</h1>
          <p>{t('Request a verification code for the phone number associated with your customer account.')}</p>
        </div>
        <form className="public-form-card" onSubmit={submitPasswordResetRequest}>
          <span className="public-eyebrow">{t('FORGOT PASSWORD')}</span>
          <h2>{t('Find your account')}</h2>
          <p>{t('Enter an email address or phone number. HUBIYE will not disclose whether an account exists.')}</p>
          <label>
            <span>{t('Email or phone number')}</span>
            <div className="form-input-icon"><Mail size={17} /><input autoComplete="username" onChange={(event) => setPasswordResetIdentifier(event.target.value)} placeholder={t('you@example.com or +252…')} required value={passwordResetIdentifier} /></div>
          </label>
          {passwordResetMessage && <p className="otp-info" role="status">{passwordResetMessage}</p>}
          {formError && <p className="form-error" role="alert"><AlertCircle size={14} /> {formError}</p>}
          <button aria-busy={busy} className="public-button public-form-submit" disabled={busy} type="submit">{busy ? <><LoaderCircle className="spin" size={17} /> {t('Please wait…')}</> : <>{t('Send recovery code')} <ArrowRight size={17} /></>}</button>
          {passwordResetMessage && <button className="text-button" onClick={() => onNavigate('/reset-password')} type="button">{t('Continue to reset password')}</button>}
          <button className="text-button" onClick={() => onNavigate('/login')} type="button">{t('Return to customer login')}</button>
        </form>
      </section>
    )
  }

  if (page === 'resetPassword') {
    return (
      <section className="auth-page">
        <div className="auth-aside">
          <AuthBrandLogo />
          <span className="public-eyebrow">{t('CUSTOMER ACCOUNT')}</span>
          <h1>{t('Reset password')}</h1>
          <p>{t('Enter the recovery code and choose a new password.')}</p>
        </div>
        <form className="public-form-card" onSubmit={submitPasswordResetConfirm}>
          <span className="public-eyebrow">{t('PASSWORD RESET')}</span>
          <h2>{t('Create a new password')}</h2>
          <label>
            <span>{t('Email or phone number')}</span>
            <div className="form-input-icon"><Mail size={17} /><input autoComplete="username" onChange={(event) => setPasswordResetIdentifier(event.target.value)} required value={passwordResetIdentifier} /></div>
          </label>
          <label>
            <span>{t('Verification code')}</span>
            <div className="form-input-icon"><ShieldCheck size={17} /><input autoComplete="one-time-code" inputMode="numeric" maxLength="6" onChange={(event) => setPasswordResetOtp(event.target.value.replace(/\D/g, ''))} pattern="\d{6}" required value={passwordResetOtp} /></div>
          </label>
          <label>
            <span>{t('New password')}</span>
            <div className="form-input-icon password-input"><LockKeyhole size={17} /><input autoComplete="new-password" minLength="10" onChange={(event) => setPasswordResetPassword(event.target.value)} required type={showRegisterPassword ? 'text' : 'password'} value={passwordResetPassword} /><button aria-label={t(showRegisterPassword ? 'Hide password' : 'Show password')} onClick={() => setShowRegisterPassword((shown) => !shown)} type="button">{showRegisterPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>
          </label>
          <label>
            <span>{t('Confirm new password')}</span>
            <div className="form-input-icon password-input"><LockKeyhole size={17} /><input autoComplete="new-password" minLength="10" onChange={(event) => setPasswordResetConfirm(event.target.value)} required type={showConfirmPassword ? 'text' : 'password'} value={passwordResetConfirm} /><button aria-label={t(showConfirmPassword ? 'Hide confirmation password' : 'Show confirmation password')} onClick={() => setShowConfirmPassword((shown) => !shown)} type="button">{showConfirmPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>
          </label>
          {passwordResetMessage && <p className="otp-info" role="status">{passwordResetMessage}</p>}
          {formError && <p className="form-error" role="alert"><AlertCircle size={14} /> {formError}</p>}
          <button aria-busy={busy} className="public-button public-form-submit" disabled={busy} type="submit">{busy ? <><LoaderCircle className="spin" size={17} /> {t('Please wait…')}</> : <>{t('Reset password')} <ArrowRight size={17} /></>}</button>
          {passwordResetMessage && <button className="text-button" onClick={() => onNavigate('/login')} type="button">{t('Return to customer login')}</button>}
        </form>
      </section>
    )
  }

  if (page === 'verifyEmail') {
    return (
      <section className="auth-page">
        <div className="auth-aside">
          <AuthBrandLogo />
          <span className="public-eyebrow">{t('CUSTOMER ACCOUNT')}</span>
          <h1>{t('Verify your email address.')}</h1>
          <p>{t('Enter the six-digit code sent to your email. The code expires after 10 minutes.')}</p>
          <div className="auth-aside-note"><Mail size={19} /> {t('If you did not request an account, you can ignore the verification email.')}</div>
        </div>
        <form className="public-form-card" onSubmit={submitEmailVerification}>
          <span className="public-eyebrow">{t('EMAIL VERIFICATION')}</span>
          <h2>{emailVerified ? t('Email verified') : t('Check your inbox')}</h2>
          {emailVerified ? (
            <>
              {emailVerificationMessage && <p className="otp-info" role="status">{emailVerificationMessage}</p>}
              <button className="public-button public-form-submit" onClick={() => onNavigate('/login')} type="button">{t('Go to customer login')} <ArrowRight size={17} /></button>
            </>
          ) : (
            <>
              <p>{t('Use the code from your HUBIYE PRO verification email. If no code arrives, you can request another.')}</p>
              <label>
                <span>{t('Email address')}</span>
                <div className="form-input-icon"><Mail size={17} /><input autoComplete="email" onChange={(event) => onVerificationEmailChange(event.target.value)} required type="email" value={verificationEmail} /></div>
              </label>
              <label>
                <span>{t('Six-digit verification code')}</span>
                <div className="form-input-icon"><ShieldCheck size={17} /><input autoComplete="one-time-code" inputMode="numeric" maxLength={6} onChange={(event) => setEmailVerificationCode(event.target.value.replace(/\D/g, ''))} pattern="\d{6}" required value={emailVerificationCode} /></div>
              </label>
              {emailVerificationMessage && <p className="otp-info" role="status">{emailVerificationMessage}</p>}
              {formError && <p className="form-error" role="alert"><AlertCircle size={14} /> {formError}</p>}
              <button aria-busy={busy} className="public-button public-form-submit" disabled={busy} type="submit">{busy ? <><LoaderCircle className="spin" size={17} /> {t('Please wait…')}</> : <>{t('Verify email')} <ArrowRight size={17} /></>}</button>
              <button className="text-button" disabled={busy || resendSeconds > 0} onClick={resendEmailVerification} type="button">{resendSeconds > 0 ? t('Request another code in {seconds}s').replace('{seconds}', String(resendSeconds)) : t('Resend verification code')}</button>
              <button className="text-button" onClick={() => onNavigate('/login')} type="button">{t('Return to customer login')}</button>
            </>
          )}
        </form>
      </section>
    )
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
            <div className="form-input-icon"><Phone size={17} /><input autoComplete="tel" inputMode="tel" onChange={(event) => setRegister({ ...register, phone_number: event.target.value })} placeholder="+252XXXXXXXXX" required type="tel" value={register.phone_number} /></div>
            <small>{t('Use international E.164 format, including the country code.')}</small>
          </label>
          <label>
            <span>{t('Password')}</span>
            <div className="form-input-icon password-input"><LockKeyhole size={17} /><input autoComplete="new-password" minLength="12" onChange={(event) => setRegister({ ...register, password: event.target.value })} required type={showRegisterPassword ? 'text' : 'password'} value={register.password} /><button aria-label={t(showRegisterPassword ? 'Hide password' : 'Show password')} onClick={() => setShowRegisterPassword((shown) => !shown)} type="button">{showRegisterPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>
            <span className={`password-strength strength-${strength.score}`}><span><i /></span>{strength.label}</span>
          </label>
          <label>
            <span>{t('Confirm password')}</span>
            <div className="form-input-icon password-input"><LockKeyhole size={17} /><input autoComplete="new-password" minLength="12" onChange={(event) => setRegister({ ...register, confirm_password: event.target.value })} required type={showConfirmPassword ? 'text' : 'password'} value={register.confirm_password} /><button aria-label={t(showConfirmPassword ? 'Hide confirmation password' : 'Show confirmation password')} onClick={() => setShowConfirmPassword((shown) => !shown)} type="button">{showConfirmPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>
          </label>
          <label className="auth-consent">
            <input checked={register.terms_accepted} onChange={(event) => setRegister({ ...register, terms_accepted: event.target.checked })} required type="checkbox" />
            <span>{t('I accept the')} <a href="/terms" rel="noreferrer" target="_blank">{t('Terms of Use')}</a>.</span>
          </label>
          <label className="auth-consent">
            <input checked={register.privacy_accepted} onChange={(event) => setRegister({ ...register, privacy_accepted: event.target.checked })} required type="checkbox" />
            <span>{t('I have read the')} <a href="/privacy" rel="noreferrer" target="_blank">{t('Privacy Notice')}</a>.</span>
          </label>
          <label className="auth-consent">
            <input checked={register.sms_notifications} onChange={(event) => setRegister({ ...register, sms_notifications: event.target.checked })} type="checkbox" />
            <span>{t('Send me product safety and account updates by SMS (optional).')}</span>
          </label>
          {formError && <p className="form-error" role="alert"><AlertCircle size={14} /> {formError}</p>}
          <button aria-busy={busy} className="public-button public-form-submit" disabled={busy} type="submit">{busy ? <><LoaderCircle className="spin" size={17} /> {t('Please wait…')}</> : <>{t('Create account')} <ArrowRight size={17} /></>}</button>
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
          <div className="form-input-icon"><Mail size={17} /><input autoComplete="username" onChange={(event) => setLogin({ ...login, identifier: event.target.value })} placeholder={t('Username, you@example.com, or +252…')} required value={login.identifier} /></div>
        </label>
        <label>
          <span>{t('Password')}</span>
          <div className="form-input-icon password-input"><LockKeyhole size={17} /><input autoComplete="current-password" onChange={(event) => setLogin({ ...login, password: event.target.value })} required type={showLoginPassword ? 'text' : 'password'} value={login.password} /><button aria-label={t(showLoginPassword ? 'Hide password' : 'Show password')} onClick={() => setShowLoginPassword((shown) => !shown)} type="button">{showLoginPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button></div>
        </label>
        <div className="auth-form-options">
          <label className="auth-consent"><input checked={login.remember_me} onChange={(event) => setLogin({ ...login, remember_me: event.target.checked })} type="checkbox" /><span>{t('Remember me on this device')}</span></label>
          <button className="text-button" onClick={() => onNavigate('/forgot-password')} type="button">{t('Forgot password?')}</button>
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
