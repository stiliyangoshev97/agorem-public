/** @fileoverview Shared pagination constants, so the client and server agree on the batch.
 * PAGE_SIZE is the row lists (the account ledger, the Understand and Sign readings + signed documents).
 * GRID_PAGE_SIZE is the products catalogue grid (browsing is the page's job, so it shows more).
 * ACCOUNT_GRID_PAGE_SIZE is the account's secondary product grids (products used + products that fit you),
 * kept tighter because the account stacks two of them and should not become a wall of cards. */
export const PAGE_SIZE = 5;

export const GRID_PAGE_SIZE = 6;

export const ACCOUNT_GRID_PAGE_SIZE = 4;
