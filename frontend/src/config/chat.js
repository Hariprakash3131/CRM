// Chat widget settings (apps/chatbot).
export const LANGUAGES = [
  { value: 'en', label: 'English' },
  { value: 'ta', label: 'தமிழ் (Tamil)' },
  { value: 'hi', label: 'हिन्दी (Hindi)' },
]
export const POLL_MS = 5000 // while a recruiter is answering
export const CV_MAX = 5 * 1024 * 1024

export const CHAT_STATES = [
  { value: 'handed_over', label: 'Waiting for a recruiter' },
  { value: 'active', label: 'Bot is answering' },
  { value: 'completed', label: 'Completed' },
  { value: 'closed', label: 'Closed' },
]

// The chat is remembered per company for this browser tab, so moving between pages keeps it.
const key = (company) => `crm.chat.${company}`
export function loadChat(company) {
  try {
    return JSON.parse(sessionStorage.getItem(key(company))) || null
  } catch {
    return null
  }
}
export function saveChat(company, chat) {
  try {
    if (chat) sessionStorage.setItem(key(company), JSON.stringify(chat))
    else sessionStorage.removeItem(key(company))
  } catch {
    // storage blocked: the chat simply is not remembered
  }
}
