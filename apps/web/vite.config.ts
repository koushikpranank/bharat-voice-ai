import { defineConfig, loadEnv, type ViteDevServer } from 'vite';
import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { localWorkspaceRequest, workspaceCredential } from './server/workspaceAccess.mjs';

export default defineConfig(({ command, mode }) => {
  const environment = loadEnv(mode, fileURLToPath(new URL('../../', import.meta.url)), '');
  const credential = command === 'serve' ? workspaceCredential(environment) : '';
  const installAccess = (server: Pick<ViteDevServer, 'middlewares'>) => {
    server.middlewares.use('/v1', (request, response, next) => {
      if (!localWorkspaceRequest(request.headers)) {
        response.statusCode = 403;
        response.setHeader('Content-Type', 'application/json');
        response.end(JSON.stringify({ detail: 'Workspace requests must originate from this local studio.' }));
        return;
      }
      request.headers.authorization = `Bearer ${credential}`;
      next();
    });
  };
  return {
    plugins: [react(), tailwindcss(), {
      name: 'private-local-workspace',
      configureServer: installAccess,
      configurePreviewServer: installAccess,
    }],
    server: {
      host: '127.0.0.1', port: 5173, strictPort: true,
      proxy: {
        '/v1': { target: 'http://127.0.0.1:8000', ws: false },
        '/healthz': 'http://127.0.0.1:8000',
      },
    },
    preview: { host: '127.0.0.1', port: 4173, strictPort: true },
  };
});
