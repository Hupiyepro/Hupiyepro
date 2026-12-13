import { readFileSync } from 'node:fs'
import { networkInterfaces } from 'node:os'
import { isIPv4 } from 'node:net'
import { resolve } from 'node:path'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig, loadEnv } from 'vite'

function isPrivateIpv4(address) {
  const [first, second] = address.split('.').map(Number)
  return first === 10 || (first === 172 && second >= 16 && second <= 31) || (first === 192 && second === 168)
}

function detectLanIpv4() {
  const adapters = Object.entries(networkInterfaces()).sort(([left], [right]) => {
    const preferred = (name) => /wi-?fi|wlan/i.test(name)
    return Number(preferred(right)) - Number(preferred(left))
  })

  for (const [, addresses] of adapters) {
    const address = addresses?.find((item) =>
      (item.family === 'IPv4' || item.family === 4) &&
      !item.internal &&
      isIPv4(item.address) &&
      isPrivateIpv4(item.address),
    )
    if (address) return address.address
  }
  return ''
}

export default defineConfig(({ mode }) => {
  const isDevelopment = mode === 'development'
  const env = loadEnv(mode, process.cwd(), '')
  const keyFile = env.HUBIYE_DEV_HTTPS_KEY_FILE?.trim()
  const certFile = env.HUBIYE_DEV_HTTPS_CERT_FILE?.trim()

  if (isDevelopment && Boolean(keyFile) !== Boolean(certFile)) {
    throw new Error('Set both HUBIYE_DEV_HTTPS_KEY_FILE and HUBIYE_DEV_HTTPS_CERT_FILE to enable local HTTPS.')
  }

  const https = isDevelopment && keyFile && certFile
    ? {
        key: readFileSync(resolve(process.cwd(), keyFile)),
        cert: readFileSync(resolve(process.cwd(), certFile)),
      }
    : undefined

  return {
    plugins: [react(), tailwindcss()],
    define: {
      __HUBIYE_DEV_LAN_IP__: JSON.stringify(isDevelopment ? detectLanIpv4() : ''),
    },
    server: {
      host: isDevelopment ? '0.0.0.0' : undefined,
      port: 5173,
      strictPort: true,
      ...(https ? { https } : {}),
    },
  }
})
