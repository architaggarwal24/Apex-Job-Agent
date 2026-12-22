// frontend/src/components/ui/Toast.jsx - a page's own message ({ok, text}), in the one toast style.
'use client'
import { AnimatePresence, motion } from 'motion/react'

export default function Toast({ msg }) {
  return (
    <AnimatePresence>{msg && <motion.div key="toast" className={`toast glass ${msg.ok ? 'ok' : 'err'}`} role="status"
      initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 8, transition: { duration: 0.12 } }}>{msg.text}</motion.div>}</AnimatePresence>
  )
}
