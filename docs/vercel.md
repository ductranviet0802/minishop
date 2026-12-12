# Deploy Mini Shop to Vercel

Vercel builds the repository root with the FastAPI preset and Python 3.12. It serves `app/main.py` and the bundled Swagger UI assets. Mini Shop stores all changes in a hosted PostgreSQL database. [FastAPI on Vercel](https://vercel.com/docs/frameworks/backend/fastapi)

## Prepare PostgreSQL

1. Create a dedicated PostgreSQL database for the preview lab with a provider such as Neon. Use synthetic data and keep Vercel Deployment Protection enabled for a shared lab. Use a separate database for each environment that needs independent data.
2. Copy the **direct** connection URL for the schema owner from your database provider. Keep its TLS parameters, such as `sslmode=require`. Run these commands from the repository root in PowerShell with `uv` installed. The prompt masks the URL as you paste it.

   ```powershell
   uv venv --python 3.12 --allow-existing .venv
   uv pip install --python .\.venv\Scripts\python.exe --require-hashes -r requirements.txt
   $env:MINISHOP_DATABASE_URL = [System.Net.NetworkCredential]::new('', (Read-Host 'Schema owner connection URL' -AsSecureString)).Password
   .\.venv\Scripts\python.exe -m alembic upgrade head
   ```

3. After migration succeeds, load the `lab-v1` sample data for the Swagger exercises. The seed command can be rerun safely and preserves existing lab changes.

   ```powershell
   .\.venv\Scripts\python.exe -c "from app.database import create_engine_and_session_factory; from app.seed import seed; engine, _ = create_engine_and_session_factory(); print('Fixture applied' if seed(engine) else 'Fixture already applied')"
   Remove-Item Env:MINISHOP_DATABASE_URL
   ```

4. Connect to the lab database over TLS as the owner. Create a dedicated login with SQL and grant the API permissions below. Replace `minishop` with the actual database name and use a generated password in the SQL session. Keep the password out of saved scripts and shell history. Use the runtime login's direct connection URL in Vercel. [Managing PostgreSQL roles in Neon](https://neon.com/docs/manage/roles#manage-roles-with-sql)

   ```sql
   CREATE ROLE minishop_runtime LOGIN PASSWORD '<generated-password>';
   GRANT CONNECT ON DATABASE minishop TO minishop_runtime;
   GRANT USAGE ON SCHEMA public TO minishop_runtime;
   GRANT SELECT ON public.products, public.customers, public.carts, public.cart_items,
       public.orders, public.order_items TO minishop_runtime;
   GRANT INSERT ON public.customers, public.carts, public.cart_items,
       public.orders, public.order_items TO minishop_runtime;
   GRANT UPDATE ON public.carts, public.cart_items, public.orders TO minishop_runtime;
   ```

Run Alembic with the owner connection before a deployment that introduces migrations. Vercel uses only the runtime connection.

## Deploy a preview

With Node.js and npm installed, run these commands from the repository root. `vercel link` lets you select or create the Vercel project and `env add` prompts for the runtime URL. [Deploying with the Vercel CLI](https://vercel.com/docs/projects/deploy-from-cli)

```powershell
npx vercel@latest login
npx vercel@latest link
npx vercel@latest env add MINISHOP_DATABASE_URL preview --type secret
npx vercel@latest deploy
```

For a Git-connected project, use the repository root, the FastAPI preset, and default build settings. Set `MINISHOP_DATABASE_URL` as a Secret in the Preview environment before deploying the preview branch. [Vercel environment variable types](https://vercel.com/changelog/environment-variables-now-use-config-and-secret-types)

Open `/docs` on the deployment URL. `/health/live` checks that FastAPI started, `/health/ready` checks database access, and `/api/v1/products` returns four products after seeding. If readiness returns `503`, verify the runtime URL, the migration, and the runtime role's grants.
