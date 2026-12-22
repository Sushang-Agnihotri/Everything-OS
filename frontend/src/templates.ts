const step = (tool: string, args: Record<string, unknown> = {}, only_if = '') => ({ tool, args, only_if })

export const TEMPLATES = [
  { name: 'Tell me when a web page changes', hint: 'Enter the page address, then schedule it every few hours.', steps: [step('web.watch', { url: '' }), step('notify.show', { message: 'A page you watch has changed: {{step1.url}}' }, '{{step1.changed}}')] },
  { name: 'Weekly research report', hint: 'Enter your topic, then schedule it weekly.', steps: [step('web.research', { topic: '' }), step('documents.report', { title: 'Weekly research', content: '{{step1.text}}', format: 'pdf' })] },
  { name: 'Read each new invoice', hint: 'Schedule it with "When a file arrives" on your invoice folder.', steps: [step('documents.invoices', { paths: ['{{new_file}}'] }), step('notify.show', { message: 'Invoice details saved: {{step1.file}}' })] },
  { name: 'Back up a folder', hint: 'Enter the folder, then schedule it daily or weekly.', steps: [step('files.backup', { folder: '' })] },
  { name: 'Tidy Downloads', hint: 'Enter your Downloads folder. You see every move before it happens.', steps: [step('files.organize', { folder: '', by: 'type_year' })] },
]
