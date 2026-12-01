import Nav from './Nav'
import Footer from './Footer'

export default function Shell({ children }) {
  return <><Nav /><main id="main" className="page">{children}</main><Footer /></>
}
