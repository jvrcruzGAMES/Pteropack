import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vite';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const panelSdkDir = path.resolve(__dirname, '../.panel/packages/sdk');
const hasPanelSdk = fs.existsSync(panelSdkDir);

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: hasPanelSdk
      ? {}
      : {
          '@pterodactyl/sdk': path.resolve(__dirname, 'src/sdk-shim/pterodactyl-sdk.ts'),
        },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    lib: {
      entry: path.resolve(__dirname, 'src/client/index.tsx'),
      formats: ['es'],
      fileName: () => 'client.js',
    },
    rollupOptions: {
      external: hasPanelSdk
        ? ['react', 'react-dom', 'react/jsx-runtime', '@pterodactyl/sdk']
        : ['react', 'react-dom', 'react/jsx-runtime'],
    },
  },
});
