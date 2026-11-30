import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 180000, // LLM calls can be slow
})

const asFile = (content, name) =>
  content instanceof File ? content : new File([content ?? ''], name, { type: 'text/plain' })

export async function analyzeImpact({ oldDom, newDom, testSuite, testSuiteName, useAi, threshold, selectionMode, expectedTests }) {
  const form = new FormData()
  form.append('old_dom', asFile(oldDom, 'old_dom.html'))
  form.append('new_dom', asFile(newDom, 'new_dom.html'))
  form.append('test_suite', asFile(testSuite, testSuiteName || 'test_suite.json'))
  form.append('use_ai', useAi)
  form.append('threshold', threshold)
  form.append('selection_mode', selectionMode)
  if (expectedTests?.trim()) form.append('expected_tests', expectedTests)
  const { data } = await api.post('/analyze-impact', form)
  return data
}

export async function getSample() {
  const { data } = await api.get('/sample')
  return data
}
