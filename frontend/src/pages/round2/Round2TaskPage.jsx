import { useOutletContext, useParams } from 'react-router-dom'
import TaskWorkspace from '../../components/round2/TaskWorkspace.jsx'

// /portal/round2/:id/{code|debug|problem|project}/:task — a fresh workspace for each task, so
// one task's code never shows up in the next.
export default function Round2TaskPage() {
  const { id, task } = useParams()
  const { test } = useOutletContext()
  return <TaskWorkspace key={task} id={id} taskId={task} test={test} />
}
