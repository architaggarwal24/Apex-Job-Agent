import Shell from '@/components/Shell'
import Dashboard from '@/components/Dashboard'
export const metadata = { title: 'Dashboard', robots: { index: false } }
export default function Page() { return <Shell><Dashboard /></Shell> }
