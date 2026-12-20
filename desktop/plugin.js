/**
 * simple-pay page for Hermes Desktop and the Webapp: Settings → Plugins → simple-pay
 * (Status, Cards, History; the plugin.yaml settings form appears beside them as "Agent settings").
 *
 * Talks only to its own backend, dashboard/plugin_api.py (/api/plugins/simple-pay/), which returns masked
 * card data only. The card number and CVC live in the add form's state until it is sent, and are cleared on
 * success. Texts come from the backend in the plugin's language.
 */

import { Button, ConfirmDialog, host, Input, ListRow, queryClient, useQuery } from '@hermes/plugin-sdk'
import { useState } from 'react'
import { jsx, jsxs } from 'react/jsx-runtime'

const ID = 'simple-pay'
const ICONS = { awaiting_3ds: '⏳', failed: '❌', succeeded: '✅', unknown: '❔' }
const LOOPBACK = ['localhost', '127.0.0.1', '[::1]', '::1']
const MUTED = { color: 'var(--ui-text-secondary)' }
const DANGER = { color: 'var(--dt-destructive, var(--ui-text-primary))' }

let rest = () => Promise.reject(new Error('simple-pay is not loaded'))

const fmt = (text, vars) => String(text ?? '').replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m))
const refresh = () => queryClient.invalidateQueries({ queryKey: [ID] })
const useData = (name, opts = {}) => useQuery({ queryKey: [ID, name], queryFn: () => rest('/' + name), ...opts })

// Plain HTTP off this machine: the card number would cross the network unencrypted.
const insecureTransport = () => location.protocol === 'http:' && !LOOPBACK.includes(location.hostname)

async function post(path, body, onMessage) {
  try {
    const r = await rest(path, { body, method: 'POST' })
    onMessage?.(r.ok ? { text: r.message } : { error: true, text: r.error })
    return r
  } catch (e) {
    onMessage?.({ error: true, text: String(e?.message ?? e) })
    return { ok: false }
  } finally {
    refresh()
  }
}

function Message({ message }) {
  if (!message?.text) return null
  return jsx('p', { role: message.error ? 'alert' : 'status', style: { ...(message.error ? DANGER : MUTED), margin: '8px 0' }, children: message.text })
}

function Lines({ items, style }) {
  return jsx('ul', { style: { margin: '4px 0 0', paddingLeft: '1.2em', ...style }, children: items.map((x, i) => jsx('li', { children: x }, i)) })
}

// Settings shows sub-pages only in its side rail, which the Webapp's redesigned layout can hide: own tabs instead.
const SETTINGS = '/settings?tab=plugins'
const TABS = [
  ['status', `${SETTINGS}&plugin=${ID}`],
  ['cards', `${SETTINGS}&plugin=${ID}&ppage=cards`],
  ['history', `${SETTINGS}&plugin=${ID}&ppage=history`],
  ['agent_settings', `${SETTINGS}&agent=${ID}`]
]

function Tabs({ current, s }) {
  return jsx('div', {
    style: { display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 16 },
    children: TABS.map(([name, href]) =>
      jsx(Button, {
        'aria-current': name === current ? 'page' : undefined,
        onClick: () => host.navigate(href),
        size: 'sm',
        variant: name === current ? 'default' : 'secondary',
        children: s[name]
      }, name)
    )
  })
}

/** Loads the page texts first; the backend is off when the agent half is disabled or Hermes was not restarted. */
function Page({ body, name }) {
  const q = useData('strings', { staleTime: 60_000 })
  if (q.isLoading) return jsx('p', { style: MUTED, children: '…' })
  if (!q.data?.strings) {
    return jsxs('div', {
      children: [
        jsx('p', { children: 'The simple-pay backend is not reachable.' }),
        jsx('p', { style: MUTED, children: 'Turn simple-pay on for this agent in Capabilities → Plugins, then restart Hermes.' }),
        jsx(Button, { onClick: refresh, size: 'sm', variant: 'secondary', children: 'Retry' })
      ]
    })
  }
  const s = q.data.strings
  return jsxs('div', { children: [jsx(Tabs, { current: name, s }), jsx(body, { s })] })
}

function Status({ s }) {
  const q = useData('status')
  const d = q.data
  if (q.isLoading) return jsx('p', { style: MUTED, children: '…' })
  if (!d?.ok) return jsx(Message, { message: { error: true, text: d?.error ?? String(q.error?.message ?? q.error) } })
  const payments = { insecure: '🟡 ' + s.payments_insecure, ok: '🟢 ' + s.payments_ok, refused: '🔴 ' + s.payments_refused }
  const value = text => jsx('span', { style: MUTED, children: text })
  return jsxs('div', {
    children: [
      jsx(ListRow, { action: value(d.version), title: s.version }),
      jsx(ListRow, {
        action: value(d.policy),
        description: d.policy !== d.policy_configured ? fmt(s.policy_pending, { configured: d.policy_configured }) : undefined,
        title: s.policy
      }),
      jsx(ListRow, { action: value(d.language), title: s.language }),
      jsx(ListRow, {
        below: d.problems.length ? jsx(Lines, { items: d.problems }) : undefined,
        description: payments[d.payments],
        title: s.payments
      }),
      jsx(ListRow, {
        below: d.warnings.length ? jsx(Lines, { items: d.warnings, style: MUTED }) : undefined,
        description: d.warnings.length ? undefined : s.no_warnings,
        title: s.warnings
      }),
      jsx(Button, { onClick: refresh, size: 'sm', variant: 'secondary', children: s.refresh })
    ]
  })
}

function CardRow({ card, manage, onMessage, s }) {
  const [limits, setLimits] = useState(null) // null: not editing
  const [removing, setRemoving] = useState(false)
  const marks = [card.default && s.default, card.expired && '⚠️ ' + s.expired].filter(Boolean)
  const saveLimits = async () => {
    if ((await post('/cards/limits', { alias: card.alias, limits }, onMessage)).ok) setLimits(null)
  }
  const editor = jsxs('div', {
    style: { alignItems: 'center', display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 6 },
    children: [
      jsx('div', { style: { flex: '1 1 14rem' }, children: jsx(Input, { 'aria-label': s.limits, onChange: e => setLimits(e.target.value), placeholder: s['field.limits_hint'], value: limits ?? '' }) }),
      jsx(Button, { onClick: saveLimits, size: 'sm', children: s.save }),
      jsx(Button, { onClick: () => setLimits(null), size: 'sm', variant: 'ghost', children: s.cancel })
    ]
  })
  return jsxs('div', {
    children: [
      jsx(ListRow, {
        action: !manage ? undefined : jsxs('div', {
          style: { display: 'flex', flexWrap: 'wrap', gap: 6, justifyContent: 'flex-end' },
          children: [
            card.default ? null : jsx(Button, { onClick: () => post('/cards/default', { alias: card.alias }, onMessage), size: 'sm', variant: 'secondary', children: s.make_default }),
            jsx(Button, { onClick: () => setLimits(card.limits_raw), size: 'sm', variant: 'secondary', children: s.limits }),
            jsx(Button, { onClick: () => setRemoving(true), size: 'sm', variant: 'destructiveOutline', children: s.remove })
          ]
        }),
        below: limits === null ? undefined : editor,
        description: [card.card, card.expiry, card.limits, ...marks].join(' · '),
        title: (card.default ? '⭐ ' : '') + card.alias
      }),
      jsx(ConfirmDialog, {
        cancelLabel: s.cancel,
        confirmLabel: s.remove,
        description: s.remove_text,
        destructive: true,
        onClose: () => setRemoving(false),
        onConfirm: () => post('/cards/remove', { alias: card.alias }, onMessage).then(() => setRemoving(false)),
        open: removing,
        title: fmt(s.remove_title, { alias: card.alias })
      })
    ]
  })
}

const EMPTY = { alias: '', cvc: '', expiry: '', holder: '', limits: '', pan: '' }
const FIELDS = [
  ['alias', { placeholder: 'field.alias_hint' }],
  ['holder', { autoComplete: 'off' }],
  ['pan', { inputMode: 'numeric', type: 'password' }],
  ['expiry', { inputMode: 'numeric', placeholder: 'MM/YY' }],
  ['cvc', { inputMode: 'numeric', type: 'password' }],
  ['limits', { placeholder: 'field.limits_hint' }]
]

function AddCard({ onDone, onMessage, s }) {
  const [form, setForm] = useState(EMPTY)
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const save = async e => {
    e.preventDefault()
    setBusy(true)
    const r = await post('/cards', form, onMessage)
    setBusy(false)
    setErrors(r.errors ?? {})
    if (r.ok) {
      setForm(EMPTY)
      onDone()
    }
  }
  return jsxs('form', {
    autoComplete: 'off',
    onSubmit: save,
    style: { display: 'grid', gap: 10, margin: '12px 0', maxWidth: '26rem' },
    children: [
      ...FIELDS.map(([name, props]) =>
        jsxs('label', {
          style: { display: 'grid', gap: 4 },
          children: [
            jsx('span', { children: s['field.' + name] }),
            jsx(Input, {
              ...props,
              'aria-invalid': errors[name] ? true : undefined,
              name: 'sp-' + name,
              onChange: e => setForm(f => ({ ...f, [name]: e.target.value })),
              placeholder: props.placeholder ? s[props.placeholder] ?? props.placeholder : undefined,
              value: form[name]
            }),
            errors[name] ? jsx('span', { style: DANGER, children: errors[name] }) : null
          ]
        }, name)
      ),
      jsxs('div', {
        style: { display: 'flex', gap: 8 },
        children: [
          jsx(Button, { disabled: busy, type: 'submit', children: s.save }),
          jsx(Button, { onClick: () => { setForm(EMPTY); onDone() }, type: 'button', variant: 'ghost', children: s.cancel })
        ]
      })
    ]
  })
}

function Cards({ s }) {
  const q = useData('cards')
  const [adding, setAdding] = useState(false)
  const [message, setMessage] = useState(null)
  const d = q.data
  if (q.isLoading) return jsx('p', { style: MUTED, children: '…' })
  return jsxs('div', {
    children: [
      d?.ok && !d.manage ? jsx('p', { style: MUTED, children: s.manage_off }) : null,
      d?.manage && insecureTransport() ? jsx('p', { role: 'alert', style: { ...DANGER, fontWeight: 600 }, children: '⚠️ ' + s.insecure_transport }) : null,
      jsx('p', { style: MUTED, children: s.card_note }),
      d?.ok === false ? jsx(Message, { message: { error: true, text: d.error } }) : null,
      ...(d?.cards ?? []).map(card => jsx(CardRow, { card, manage: d.manage, onMessage: setMessage, s }, card.alias)),
      d?.ok && !d.cards.length ? jsx('p', { style: MUTED, children: s.cards_empty }) : null,
      jsx(Message, { message }),
      !d?.manage ? null : adding
        ? jsx(AddCard, { onDone: () => setAdding(false), onMessage: setMessage, s })
        : jsx(Button, { onClick: () => { setMessage(null); setAdding(true) }, size: 'sm', children: s.add_card })
    ]
  })
}

function History({ s }) {
  const q = useData('history')
  const d = q.data
  if (q.isLoading) return jsx('p', { style: MUTED, children: '…' })
  if (!d?.ok) return jsx(Message, { message: { error: true, text: d?.error ?? String(q.error?.message ?? q.error) } })
  if (!d.payments.length) return jsx('p', { style: MUTED, children: s.history_empty })
  return jsxs('div', {
    children: [
      ...d.payments.map((p, i) =>
        jsx(ListRow, {
          description: [new Date(p.ts * 1000).toLocaleString(), p.card, s['result.' + p.status] ?? p.status].join(' · '),
          title: `${ICONS[p.status] ?? '❔'} ${p.site} · ${p.amount} ${p.currency}`
        }, i)
      ),
      jsx(Button, { onClick: refresh, size: 'sm', variant: 'secondary', children: s.refresh })
    ]
  })
}

const page = (name, body) => () => jsx(Page, { body, name })

export default {
  id: ID,
  name: 'simple-pay',
  register(ctx) {
    rest = (path, opts) => ctx.rest(path, opts)
    ctx.onDispose(() => queryClient.removeQueries({ queryKey: [ID] }))
    ctx.registerSettingsPage({
      children: [
        { id: 'cards', render: page('cards', Cards), title: 'Cards' },
        { id: 'history', render: page('history', History), title: 'History' }
      ],
      icon: 'credit-card',
      id: 'settings',
      render: page('status', Status),
      title: 'simple-pay'
    })
  }
}
