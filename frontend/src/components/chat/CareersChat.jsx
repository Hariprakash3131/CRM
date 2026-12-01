import { useMatch } from 'react-router-dom'
import ChatWidget from './ChatWidget.jsx'

// The widget on the public career site: knows the company and, on a job page, the job.
export default function CareersChat() {
  const site = useMatch('/careers/:company/*')
  const jobPage = useMatch('/careers/:company/jobs/:slug/*')
  if (!site) return null
  return <ChatWidget company={site.params.company} job={jobPage?.params.slug} />
}
