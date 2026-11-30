import { useEffect, useRef, useState } from 'react'

// Monaco code editor (loaded on demand). Reports pastes so the page can log them; the server
// decides what a "copy flag" is. Falls back to a plain textarea if Monaco cannot load.
export default function CodeEditor({ value, language, onChange, onPaste, readOnly = false, label = 'Code editor', height = 'min(60vh, 520px)' }) {
  const host = useRef(null)
  const editor = useRef(null)
  const handlers = useRef({ onChange, onPaste })
  handlers.current = { onChange, onPaste }
  const [fallback, setFallback] = useState(false)

  useEffect(() => {
    let disposed = false
    import('../../editor/monaco.js')
      .then(({ default: monaco }) => {
        if (disposed || !host.current) return
        editor.current = monaco.editor.create(host.current, {
          value,
          language,
          readOnly,
          automaticLayout: true,
          minimap: { enabled: false },
          fontSize: 14,
          scrollBeyondLastLine: false,
          tabSize: 4,
          ariaLabel: label,
        })
        editor.current.onDidChangeModelContent(() => handlers.current.onChange?.(editor.current.getValue()))
        editor.current.onDidPaste((e) => {
          const text = editor.current.getModel().getValueInRange(e.range)
          handlers.current.onPaste?.(text.length)
        })
      })
      .catch(() => !disposed && setFallback(true))
    return () => {
      disposed = true
      editor.current?.dispose()
      editor.current = null
    }
    // the editor is created once; value / language changes are applied below
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const ed = editor.current
    if (ed && value !== ed.getValue()) ed.setValue(value ?? '')
  }, [value])
  useEffect(() => {
    const ed = editor.current
    if (!ed) return
    import('../../editor/monaco.js').then(({ default: monaco }) => monaco.editor.setModelLanguage(ed.getModel(), language))
  }, [language])

  if (fallback) {
    return (
      <textarea aria-label={label} value={value} readOnly={readOnly} spellCheck={false}
        onChange={(e) => onChange?.(e.target.value)}
        onPaste={(e) => onPaste?.(e.clipboardData.getData('text').length)}
        className="w-full rounded-md border border-slate-300 bg-slate-900 p-3 font-mono text-sm text-slate-100" style={{ height }} />
    )
  }
  return <div ref={host} data-testid="code-editor" className="w-full overflow-hidden rounded-md border border-slate-300" style={{ height }} />
}
