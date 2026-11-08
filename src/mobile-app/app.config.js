const fs = require('fs');

// google-services.json (Firebase, notifications Android) reste hors Git :
// en local, fichier à la racine de l'app ; sur EAS, variable de type fichier GOOGLE_SERVICES_JSON.
module.exports = ({ config }) => {
  const file =
    process.env.GOOGLE_SERVICES_JSON ?? (fs.existsSync('./google-services.json') ? './google-services.json' : undefined);
  if (!file && process.env.EAS_BUILD === 'true') {
    throw new Error('google-services.json absent : créer la variable EAS GOOGLE_SERVICES_JSON (docs/plan/04-mise-en-service-lot1.md).');
  }
  return file ? { ...config, android: { ...config.android, googleServicesFile: file } } : config;
};
