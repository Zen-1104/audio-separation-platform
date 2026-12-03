import js from '@eslint/js';
import reactHooks from 'eslint-plugin-react-hooks';
const browserGlobals = Object.fromEntries(['AbortController', 'Blob', 'Element', 'File', 'FormData', 'HTMLAudioElement', 'IntersectionObserver', 'URL', 'URLSearchParams', 'cancelAnimationFrame', 'clearInterval', 'clearTimeout', 'console', 'document', 'fetch', 'localStorage', 'navigator', 'performance', 'requestAnimationFrame', 'setInterval', 'setTimeout', 'window'].map(name => [name, 'readonly']));
export default [{
  ignores: ['dist/**', 'node_modules/**', 'coverage/**']
}, {
  files: ['src/**/*.{js,jsx}', 'tests/**/*.js'],
  languageOptions: {
    ecmaVersion: 'latest',
    sourceType: 'module',
    globals: browserGlobals,
    parserOptions: {
      ecmaFeatures: {
        jsx: true
      }
    }
  },
  plugins: {
    'react-hooks': reactHooks
  },
  rules: {
    ...js.configs.recommended.rules,
    ...reactHooks.configs.recommended.rules,
    // Core ESLint does not count references in JSX as variable uses.
    'no-unused-vars': 'off'
  }
}];
