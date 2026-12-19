# Je pars d'une image Node légère : le frontend n'a besoin de rien d'autre pour builder et servir les pages.
FROM node:20-alpine

WORKDIR /app

# Je copie d'abord les manifestes pour que Docker réutilise le cache des dépendances tant qu'elles ne changent pas.
COPY package*.json ./
RUN npm install

COPY . .

# Je reçois l'URL de l'API en argument de build parce que Next.js fige
# les variables NEXT_PUBLIC_* dans le JavaScript au moment du build :
# une variable d'exécution arriverait trop tard.
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
RUN npm run build

EXPOSE 3000

CMD ["npm", "start", "--", "-p", "3000", "-H", "0.0.0.0"]
