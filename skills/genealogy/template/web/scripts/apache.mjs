// `npm run prepare-apache`: after export and build, copies the generated apache.htaccess (from tools/export_web.py)
// into dist/.htaccess. It must not live in public/ – otherwise Cloudflare and Netlify would serve the hash publicly.
import { copyFileSync, existsSync } from "node:fs";

if (!existsSync("apache.htaccess")) {
  console.error("ERROR: web/apache.htaccess is missing. Update the project (new_project.py) and run again: npm run prepare-apache");
  process.exit(1);
}
if (!existsSync("dist/index.html")) {
  console.error("ERROR: the built website (dist/) is missing. Run the full command: npm run prepare-apache");
  process.exit(1);
}
copyFileSync("apache.htaccess", "dist/.htaccess");
console.log([
  "The Apache website is ready in web/dist/ together with dist/.htaccess (a hidden file – some FTP clients",
  "need hidden files enabled, otherwise .htaccess is not uploaded and the site stays open to everyone).",
  "Upload the entire contents of dist/ to the root of your domain or subdomain (not a subfolder), then verify:",
  "  npm run verify -- --url https://your-site-address",
].join("\n"));
