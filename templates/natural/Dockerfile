# agf make natural page: the page check of Impeccable (Apache-2.0). Build: docker build -t agf-impeccable:4.13.16 templates/natural
FROM node:22-slim
RUN npm install -g --ignore-scripts impeccable@4.13.16 && npm ls -g --json > /installed.json
USER node
WORKDIR /work
ENTRYPOINT ["impeccable"]
