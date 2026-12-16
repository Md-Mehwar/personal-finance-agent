import { useEffect, useState } from 'react'
import { Bell } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { apiRequest } from '../services/api'
import { useResource } from '../services/resource'
import type { Notices } from '../types-finance'
import { dateLabel } from '../utils'
import { Dialog, Status, useAction } from './UI'

export function Notifications() {
  const [open, setOpen] = useState(false)
  const resource = useResource<Notices>('/notifications')
  const { refresh } = resource
  const action = useAction()
  const navigate = useNavigate()
  useEffect(() => {
    window.addEventListener('pfa:financial-change', refresh)
    const interval = window.setInterval(refresh, 60_000)
    return () => {
      window.removeEventListener('pfa:financial-change', refresh)
      window.clearInterval(interval)
    }
  }, [refresh])
  return <>
    <button className="icon-button notification-button" type="button" aria-label={`Notifications${resource.data?.unread ? `, ${resource.data.unread} unread` : ''}`} onClick={() => { setOpen(true); refresh() }}>
      <Bell size={18} />{!!resource.data?.unread && <span aria-hidden="true">{Math.min(resource.data.unread, 99)}{resource.data.unread > 99 ? '+' : ''}</span>}
    </button>
    {open && <Dialog title="Notifications" onClose={() => setOpen(false)}>
      <div className="actions"><button className="button button-soft" disabled={action.busy || !resource.data?.unread} onClick={() => void action.run(async () => {
        await apiRequest('/notifications/read-all', { method: 'POST' }); refresh()
      })}>Mark all as read</button></div>
      <Status loading={resource.loading} error={resource.error ?? action.error} />
      {resource.data?.items.length === 0 && <p className="empty-state">No notifications yet.</p>}
      <ul className="plain-list">{resource.data?.items.map((item) => <li key={item.id}>
        <div><p className={item.read_at ? 'muted' : ''}>{item.message}</p><small>{dateLabel(item.created_at.slice(0, 10))}{item.read_at ? '' : ' · Unread'}</small></div>
        <div className="actions"><button className="text-button" disabled={action.busy} onClick={() => void action.run(async () => {
          if (!item.read_at) await apiRequest(`/notifications/${item.id}/read`, { method: 'POST' })
          setOpen(false); refresh(); navigate(item.destination)
        })}>Open</button>
        {!item.read_at && <button className="text-button" disabled={action.busy} onClick={() => void action.run(async () => {
          await apiRequest(`/notifications/${item.id}/read`, { method: 'POST' }); refresh()
        })}>Mark as read</button>}</div>
      </li>)}</ul>
    </Dialog>}
  </>
}
