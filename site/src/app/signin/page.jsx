import Shell from '@/components/Shell'
import AuthForm from '@/components/AuthForm'
export const metadata = { title: 'Sign in' }
export default function Page() { return <Shell><AuthForm mode="signin" /></Shell> }
