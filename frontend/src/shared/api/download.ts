/** @fileoverview Download a file from the API as a blob, then trigger a browser save.
 *
 * Uses the authenticated apiClient so the request carries the `Authorization: Bearer` header (added by the
 * client's request interceptor), exactly like every other API call. A raw <a href> or window.open to the
 * backend is a top-level navigation that cannot carry that header, so the owner-scoped PDF endpoints would
 * answer "No session". Fetching the bytes here keeps the download on the same authenticated path as the
 * rest of the app, and saves with a chosen filename. */
import { apiClient } from './client';

export const downloadCredentialedFile = async (path: string, filename: string): Promise<void> => {
  const { data } = await apiClient.get(path, { responseType: 'blob' });
  const url = URL.createObjectURL(data as Blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
};
