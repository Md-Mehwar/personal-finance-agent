import { useState, type FormEvent } from 'react'
import { ThemeSelect } from '../components/Theme'
import { Card, Dialog, PageHeader, Status, useAction } from '../components/UI'
import { PrivacyNotice } from '../components/PrivacyNotice'
import { apiRequest } from '../services/api'
import type { User } from '../types'
import type { AccountSettings, Preferences } from '../types-finance'

export function Settings({ settings, onProfile, refresh, onLogout }: { settings: AccountSettings; onProfile: (user: User) => void; refresh: () => void; onLogout: () => Promise<void> }) {
  const profile = useAction()
  const preferences = useAction()
  const password = useAction()
  const logout = useAction()
  const deletion = useAction()
  const [deleting, setDeleting] = useState(false)
  const [notice, setNotice] = useState('')
  function updateProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const name = new FormData(event.currentTarget).get('name')
    void profile.run(async () => {
      const updated = await apiRequest<User>('/settings/profile', { method: 'PATCH', body: JSON.stringify({ name }) })
      onProfile(updated); refresh(); setNotice('Profile saved.')
    })
  }
  function updatePreferences(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const payload = {
      dashboard_period: fields.get('dashboard_period'),
      budget_notifications: fields.has('budget_notifications'),
      recurring_notifications: fields.has('recurring_notifications'),
      goal_notifications: fields.has('goal_notifications'),
    }
    void preferences.run(async () => {
      await apiRequest<Preferences>('/settings/preferences', { method: 'PUT', body: JSON.stringify(payload) })
      refresh(); setNotice('Preferences saved.')
    })
  }
  function updatePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const fields = new FormData(form)
    void password.run(async () => {
      if (fields.get('confirm_password') !== fields.get('new_password')) throw new Error('The new passwords do not match.')
      await apiRequest('/settings/password', { method: 'POST', body: JSON.stringify({
        current_password: fields.get('current_password'), new_password: fields.get('new_password'),
      }) })
      form.reset(); setNotice('Password updated. Other sessions were signed out.')
    })
  }

  return <>
    <PageHeader title="Settings" detail="Manage your profile, preferences, and password." />
    {notice && <p className="success" role="status">{notice}</p>}
    <div className="chart-grid">
      <Card title="Profile">
        <form className="form-grid" onSubmit={updateProfile}>
          <label className="field-label field-wide">Display name<input name="name" defaultValue={settings.profile.name} maxLength={100} required /></label>
          <label className="field-label field-wide">Email address<input readOnly value={settings.profile.email} /></label>
          <div className="field-wide dialog-actions"><Status error={profile.error} /><button className="button button-primary" disabled={profile.busy}>Save display name</button></div>
        </form>
      </Card>
      <Card title="Preferences">
        <div className="metric-row"><span>Currency <strong>{settings.currency}</strong></span><span>Timezone <strong>{settings.timezone}</strong></span><ThemeSelect label="Color theme" /></div>
        <form className="form-grid transfer-actions" onSubmit={updatePreferences}>
          <label className="field-label field-wide">Default dashboard month<select name="dashboard_period" defaultValue={settings.preferences.dashboard_period}>
            <option value="current">Current month</option><option value="previous">Previous month</option></select></label>
          <label className="check field-wide"><input type="checkbox" name="budget_notifications" defaultChecked={settings.preferences.budget_notifications} /> Budget notifications</label>
          <label className="check field-wide"><input type="checkbox" name="recurring_notifications" defaultChecked={settings.preferences.recurring_notifications} /> Recurring payment notifications</label>
          <label className="check field-wide"><input type="checkbox" name="goal_notifications" defaultChecked={settings.preferences.goal_notifications} /> Savings goal notifications</label>
          <div className="field-wide dialog-actions"><Status error={preferences.error} /><button className="button button-primary" disabled={preferences.busy}>Save preferences</button></div>
        </form>
      </Card>
      <Card title="Change password">
        <form className="form-grid" onSubmit={updatePassword}>
          <label className="field-label field-wide">Current password<input type="password" name="current_password" autoComplete="current-password" required maxLength={128} /></label>
          <label className="field-label field-wide">New password<input type="password" name="new_password" autoComplete="new-password" minLength={10} maxLength={128} required /></label>
          <label className="field-label field-wide">Confirm new password<input type="password" name="confirm_password" autoComplete="new-password" minLength={10} maxLength={128} required /></label>
          <div className="field-wide dialog-actions"><Status error={password.error} /><button className="button button-primary" disabled={password.busy}>Update password</button></div>
        </form>
      </Card>
      <Card title="Session"><p className="muted transfer-copy">End your current session on this browser.</p><button className="button button-soft" disabled={logout.busy} onClick={() => void logout.run(onLogout)}>Log out</button><Status error={logout.error} /></Card>
      <Card title="Privacy and data use"><PrivacyNotice /></Card>
      <Card title="Delete account">
        <p className="muted transfer-copy">Permanently delete your account, financial records, conversations and sessions.</p>
        <button className="button button-danger" onClick={() => setDeleting(true)}>Delete account</button>
      </Card>
    </div>
    {deleting && <Dialog title="Permanently delete your account?" onClose={() => { if (!deletion.busy) setDeleting(false) }}>
      <form className="form-grid" onSubmit={event => {
        event.preventDefault()
        const fields = new FormData(event.currentTarget)
        void deletion.run(async () => {
          await apiRequest('/settings/account', { method: 'DELETE', body: JSON.stringify({
            password: fields.get('password'), confirm: fields.has('confirm'),
          }) })
          location.replace('/')
        })
      }}>
        <label className="field-label field-wide">Current password<input name="password" type="password" autoComplete="current-password" required maxLength={128} /></label>
        <label className="check field-wide"><input type="checkbox" name="confirm" required />I understand that this deletes all my records and cannot be undone.</label>
        <Status error={deletion.error} />
        <div className="dialog-actions field-wide">
          <button type="button" className="button button-soft" disabled={deletion.busy} onClick={() => setDeleting(false)}>Cancel</button>
          <button className="button button-danger" disabled={deletion.busy}>Delete permanently</button>
        </div>
      </form>
    </Dialog>}
  </>
}
