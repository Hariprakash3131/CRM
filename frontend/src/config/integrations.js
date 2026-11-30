// Integration kinds the API knows (apps.platform.models.IntegrationKind).
export const KINDS = [
  { kind: 'smtp', label: 'Email (SMTP / Outlook)', icon: 'bi-envelope' },
  { kind: 'msg91', label: 'SMS (MSG91)', icon: 'bi-chat-text' },
  { kind: 'whatsapp', label: 'WhatsApp Business Cloud', icon: 'bi-whatsapp' },
  { kind: 'outlook', label: 'Outlook calendar (Graph)', icon: 'bi-calendar-event' },
  { kind: 'google', label: 'Google Calendar', icon: 'bi-google' },
  { kind: 'teams', label: 'Microsoft Teams', icon: 'bi-camera-video' },
  { kind: 'azure_openai', label: 'Azure OpenAI', icon: 'bi-cpu' },
  { kind: 'app_mailbox', label: 'Application mailbox (IMAP)', icon: 'bi-inbox' },
]
