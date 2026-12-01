import Shell from '@/components/Shell'
import AuthForm from '@/components/AuthForm'
export const metadata = { title: 'Create account' }
export default function Page() { return <Shell><AuthForm mode="signup" /></Shell> }
