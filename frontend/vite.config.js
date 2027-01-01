import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({
    plugins: [react()],
    server: {
        port: 5173,
        proxy: {
            '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false },
            '/auth/google': { target: 'http://127.0.0.1:8000', changeOrigin: false },
            '/integrations/gmail': { target: 'http://127.0.0.1:8000', changeOrigin: false },
            '/healthz': { target: 'http://127.0.0.1:8000', changeOrigin: false },
        },
    },
    preview: {
        port: 4173,
        proxy: {
            '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false },
            '/auth/google': { target: 'http://127.0.0.1:8000', changeOrigin: false },
            '/integrations/gmail': { target: 'http://127.0.0.1:8000', changeOrigin: false },
            '/healthz': { target: 'http://127.0.0.1:8000', changeOrigin: false },
        },
    },
    build: {
        outDir: 'dist',
        sourcemap: false,
        rollupOptions: {
            output: {
                manualChunks: {
                    vendor: ['react', 'react-dom', 'react-router-dom'],
                    query: ['@tanstack/react-query', 'axios'],
                    charts: ['recharts'],
                },
            },
        },
    },
});
