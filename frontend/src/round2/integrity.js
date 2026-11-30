// Integrity events during Round 2: copy, paste (with size), tab switch, leaving full screen.
// Only logged; the server turns many pastes / tab switches into a flag for the recruiter.
export function watchRound2(onEvent, { tabDebounceMs = 2000 } = {}) {
  let lastTab = 0
  const tab = () => {
    const now = Date.now()
    if (now - lastTab < tabDebounceMs) return
    lastTab = now
    onEvent('tab_switch', {})
  }
  const onVisibility = () => document.hidden && tab()
  const onBlur = () => !document.hidden && tab()
  const onCopy = () => onEvent('copy', { chars: String(window.getSelection?.() || '').length })
  const onPaste = (e) => onEvent('paste', { chars: (e.clipboardData?.getData('text') || '').length })
  const onFullscreen = () => !document.fullscreenElement && onEvent('fullscreen_exit', {})
  document.addEventListener('visibilitychange', onVisibility)
  window.addEventListener('blur', onBlur)
  document.addEventListener('copy', onCopy, true)
  document.addEventListener('paste', onPaste, true)
  document.addEventListener('fullscreenchange', onFullscreen)
  return () => {
    document.removeEventListener('visibilitychange', onVisibility)
    window.removeEventListener('blur', onBlur)
    document.removeEventListener('copy', onCopy, true)
    document.removeEventListener('paste', onPaste, true)
    document.removeEventListener('fullscreenchange', onFullscreen)
  }
}

// Code drafts survive moving between tasks and a page reload (this browser only).
const key = (attempt, task) => `crm.r2.${attempt}.${task}`
export function loadDraft(attempt, task) {
  try {
    return JSON.parse(localStorage.getItem(key(attempt, task))) || null
  } catch {
    return null
  }
}
export function saveDraft(attempt, task, draft) {
  try {
    localStorage.setItem(key(attempt, task), JSON.stringify(draft))
  } catch {
    // storage full or blocked: the draft just is not kept
  }
}
