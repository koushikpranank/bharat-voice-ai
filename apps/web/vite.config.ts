import { defineConfig, loadEnv, type ViteDevServer } from 'vite';
import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { localWorkspaceRequest, workspaceCredential } from './server/workspaceAccess.mjs';

export default defineConfig(({ command, mode }) => {
  const environment = loadEnv(mode, fileURLToPath(new URL('../../', import.meta.url)), '');
  const credential = command === 'serve' ? workspaceCredential(environment) : '';
  const apiPort = Number(process.env.STUDIO_API_PORT || environment.STUDIO_API_PORT || 8000);
  if (!Number.isInteger(apiPort) || apiPort < 1 || apiPort > 65535) {
    throw new Error('STUDIO_API_PORT must be a port between 1 and 65535');
  }
  const apiTarget = `http://127.0.0.1:${apiPort}`;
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
        '/v1': { target: apiTarget, ws: false },
        '/healthz': apiTarget,
      },
    },
    preview: { host: '127.0.0.1', port: 4173, strictPort: true },
  };
});
