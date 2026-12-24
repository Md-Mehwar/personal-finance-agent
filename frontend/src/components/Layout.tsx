import { useEffect, useState, type ReactNode } from 'react'
import { ArrowLeftRight, CalendarClock, ChartNoAxesCombined, CircleDollarSign, FileBarChart, House, LogOut, Menu, PanelLeftClose, PanelLeftOpen, Settings, Sparkles, Target, Wallet, X } from 'lucide-react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { ThemeSelect } from './Theme'
import { Notifications } from './Notifications'
import { Dialog } from './UI'
import type { User } from '../types'

const nav = [
  { path: '/', title: 'Overview', icon: House },
  { path: '/transactions', title: 'Transactions', icon: ArrowLeftRight },
  { path: '/income', title: 'Income', icon: CircleDollarSign },
  { path: '/budgets', title: 'Budgets', icon: Wallet },
  { path: '/analytics', title: 'Analytics', icon: ChartNoAxesCombined },
  { path: '/goals', title: 'Savings Goals', icon: Target },
  { path: '/recurring', title: 'Recurring Payments', icon: CalendarClock },
  { path: '/reports', title: 'Reports', icon: FileBarChart },
  { path: '/agent', title: 'Financial Assistant', icon: Sparkles },
  { path: '/assistant', title: 'Ask My Spending', icon: Sparkles },
  { path: '/settings', title: 'Settings', icon: Settings },
]

export function Brand() {
  return <span className="brand-lockup"><span className="brand-mark"><ChartNoAxesCombined size={21} aria-hidden="true" /></span>
    <span>Personal Finance<span className="brand-suffix"> Agent</span></span>
  </span>
}

export function Layout({ user, onLogout, children }: { user: User; onLogout: () => Promise<void>; children: ReactNode }) {
  const { pathname } = useLocation()
  useEffect(() => {
    const title = nav.find(item => item.path === pathname)?.title
    document.title = title ? title + ' · Personal Finance Agent' : 'Personal Finance Agent'
    return () => { document.title = 'Personal Finance Agent' }
  }, [pathname])
  const [collapsed, collapse] = useState(false)
  const [drawer, setDrawer] = useState(false)
  const [signingOut, setSigningOut] = useState(false)
  const [error, setError] = useState('')
  const avatar = user.name.split(/\s+/).slice(0, 2).map((part) => part[0]).join('').toUpperCase()

  async function signOut() {
    setSigningOut(true)
    setError('')
    try { await onLogout() }
    catch (error) { setError(error instanceof Error ? error.message : 'Sign-out failed. Try again.') }
    finally { setSigningOut(false) }
  }
  const navigation = <nav className="nav-list" aria-label="Main navigation">
    {nav.map(({ path, title, icon: Icon }) => <NavLink key={path} to={path} end={path === '/'} title={title} onClick={() => setDrawer(false)}>
      <Icon size={19} aria-hidden="true" /><span>{title}</span>
    </NavLink>)}
  </nav>
  return <div className={collapsed ? 'workspace sidebar-collapsed' : 'workspace'}>
    <a href="#page-content" className="skip-link">Skip to content</a>
    <aside className="sidebar">
      <Link to="/" className="sidebar-brand" aria-label="Overview"><Brand /></Link>
      <button type="button" className="icon-button sidebar-toggle" aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} onClick={() => collapse(!collapsed)}>
        {collapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}
      </button>
      {navigation}
      <div className="sidebar-person"><span className="avatar" aria-hidden="true">{avatar}</span><div><strong>{user.name}</strong><small>{user.email}</small></div></div>
    </aside>
    <div className="workspace-main">
      <header className="topbar">
        <button type="button" className="icon-button mobile-menu" aria-label="Open navigation" onClick={() => setDrawer(true)}><Menu size={22} /></button>
        <Link className="mobile-brand" to="/" aria-label="Overview"><Brand /></Link>
        <div className="topbar-actions"><Notifications /><ThemeSelect /><button className="button button-soft" type="button" onClick={() => void signOut()} disabled={signingOut}><LogOut size={16} aria-hidden="true" />Sign out</button></div>
      </header>
      <main id="page-content" className="dashboard-content">
        {error && <p className="error" role="alert">{error}</p>}
        {children}
      </main>
    </div>
    {drawer && <Dialog title="Navigation" onClose={() => setDrawer(false)} className="mobile-drawer">
      <Brand />{navigation}
      <button className="button button-soft" onClick={() => setDrawer(false)}><X size={16} /> Close menu</button>
    </Dialog>}
  </div>
}
