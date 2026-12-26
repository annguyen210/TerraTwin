/**
 * Nhật ký xem đất (v1.48.0) — ảnh + ghi chú gắn toạ độ GPS lúc chụp, LƯU TRONG MÁY (IndexedDB), không gửi lên máy chủ.
 * Chạy được khi mất sóng ngoài thực địa. Mỗi mục gắn với một mảnh đất (khoá "lat,lon").
 */
export type VisitEntry = { id: string; plot: string; at: number; lat: number | null; lon: number | null; acc: number | null;
  distM: number | null; note: string; photo: Blob | null };

const DB = "terratwin-visit", STORE = "entries";

function open(): Promise<IDBDatabase> {
  return new Promise((res, rej) => {
    const r = indexedDB.open(DB, 1);
    r.onupgradeneeded = () => {
      const s = r.result.createObjectStore(STORE, { keyPath: "id" });
      s.createIndex("plot", "plot");
    };
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
}

export async function listEntries(plot: string): Promise<VisitEntry[]> {
  const db = await open();
  return new Promise((res, rej) => {
    const q = db.transaction(STORE).objectStore(STORE).index("plot").getAll(plot);
    q.onsuccess = () => res((q.result as VisitEntry[]).sort((a, b) => a.at - b.at));
    q.onerror = () => rej(q.error);
  });
}

export async function addEntry(e: VisitEntry): Promise<void> {
  const db = await open();
  return new Promise((res, rej) => {
    const tx = db.transaction(STORE, "readwrite");
    tx.objectStore(STORE).put(e);
    tx.oncomplete = () => res();
    tx.onerror = () => rej(tx.error);
  });
}

export async function deleteEntry(id: string): Promise<void> {
  const db = await open();
  return new Promise((res, rej) => {
    const tx = db.transaction(STORE, "readwrite");
    tx.objectStore(STORE).delete(id);
    tx.oncomplete = () => res();
    tx.onerror = () => rej(tx.error);
  });
}
