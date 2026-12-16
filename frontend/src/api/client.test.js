import { createServer } from 'node:http'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { api, errorMessage } from './client'

describe('errorMessage', () => {
  it('uses the backend detail when it is a string', () => {
    const error = { response: { status: 401, data: { detail: 'Email ose fjalëkalim i pasaktë' } } }
    expect(errorMessage(error)).toBe('Email ose fjalëkalim i pasaktë')
  })

  it('joins FastAPI validation errors and drops the "Value error, " prefix', () => {
    const error = {
      response: {
        status: 422,
        data: {
          detail: [
            { loc: ['body', 'password'], msg: 'Value error, Fjalëkalimi duhet të ketë të paktën 8 karaktere' },
            { loc: ['body', 'email'], msg: 'value is not a valid email address' },
          ],
        },
      },
    }
    expect(errorMessage(error)).toBe(
      'Fjalëkalimi duhet të ketë të paktën 8 karaktere · value is not a valid email address',
    )
  })

  it('explains when the server does not answer', () => {
    expect(errorMessage({ request: {} })).toBe('Serveri nuk përgjigjet. Kontrolloni që backend-i është i ndezur.')
  })

  it('falls back to a generic or given message', () => {
    expect(errorMessage({ response: { status: 500, data: {} } })).toBe('Diçka shkoi keq. Provoni përsëri.')
    expect(errorMessage({ response: { status: 500, data: {} } }, 'Gabim')).toBe('Gabim')
  })
})

describe('a request with a timeout', () => {
  let server
  let url

  beforeAll(async () => {
    server = createServer((request, response) => {
      if (request.url === '/slow') return // never answers
      response.setHeader('Content-Type', 'application/json')
      response.end('{"ok": true}')
    })
    await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve))
    url = `http://127.0.0.1:${server.address().port}`
  })

  afterAll(() => {
    server.closeAllConnections()
    server.close()
  })

  it('fails with ETIMEDOUT when the server does not answer in time', async () => {
    await expect(api.get(`${url}/slow`, { timeout: 100 })).rejects.toMatchObject({ code: 'ETIMEDOUT' })
  })

  it('still gets its JSON parsed when it does', async () => {
    expect((await api.get(`${url}/fast`, { timeout: 5000 })).data).toEqual({ ok: true })
  })
})
