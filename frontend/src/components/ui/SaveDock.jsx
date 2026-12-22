// frontend/src/components/ui/SaveDock.jsx
//
// The save bar of a form page: a glass dock that is there only while there is something to
// save (or something to say about the last save), so it never covers a field for nothing.
'use client'
import { AnimatePresence, motion } from 'motion/react'

export default function SaveDock({ show, children }) {
  return (
    <AnimatePresence>{show && (
      <motion.div className="save-dock glass" initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0, transition: { duration: 0.2 } }} exit={{ opacity: 0, y: 10, transition: { duration: 0.1 } }}>
        {children}</motion.div>)}</AnimatePresence>
  )
}
