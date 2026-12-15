// ACTIVE USERS: one row per computer that has the app installed.
//   POST /hello {"id": "<32 hex>"}  first start (or Info opened): adds the computer once
//   POST /bye   {"id": "<32 hex>"}  uninstall: removes it
//   GET  /count                     how many computers have it
// Every answer is {"active": n}. The id is an anonymous hash made by the app; nothing
// else (no IP, no name) is stored.
import { DurableObject } from "cloudflare:workers";

const ID = /^[0-9a-f]{32}$/;
const json = (body, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "cache-control": "no-store" },
  });

export class Users extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec("CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, since INTEGER)");
  }
  count() {
    return this.sql.exec("SELECT COUNT(*) AS n FROM users").one().n;
  }
  hello(id) {
    this.sql.exec("INSERT OR IGNORE INTO users (id, since) VALUES (?, ?)", id, Date.now());
    return this.count();
  }
  bye(id) {
    this.sql.exec("DELETE FROM users WHERE id = ?", id);
    return this.count();
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const users = env.USERS.get(env.USERS.idFromName("all"));
    if (request.method === "GET" && url.pathname === "/count") {
      return json({ active: await users.count() });
    }
    if (request.method === "POST" && (url.pathname === "/hello" || url.pathname === "/bye")) {
      let id = "";
      try {
        id = String((await request.json()).id || "");
      } catch {}
      if (!ID.test(id)) return json({ error: "bad id" }, 400);
      const active = url.pathname === "/hello" ? await users.hello(id) : await users.bye(id);
      return json({ active });
    }
    return json({ error: "not found" }, 404);
  },
};
