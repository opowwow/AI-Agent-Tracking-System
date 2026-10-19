/** @type {import('tailwindcss').Config} */
export default {
    content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
    darkMode: 'class',
    theme: {
        extend: {
            colors: {
                cyber: {
                    950: '#070a0f',
                    900: '#0d131d',
                    850: '#111827',
                    800: '#162032',
                    700: '#1e2d44',
                    600: '#2c3e5d',
                    500: '#3d547b',
                },
                telemetry: {
                    emerald: '#10b981',
                    cyan: '#06b6d4',
                    amber: '#f59e0b',
                    rose: '#f43f5e',
                    indigo: '#6366f1',
                    violet: '#8b5cf6',
                },
            },
            fontFamily: {
                mono: [
                    'JetBrains Mono',
                    'Fira Code',
                    'ui-monospace',
                    'SFMono-Regular',
                    'Menlo',
                    'Monaco',
                    'Consolas',
                    'monospace',
                ],
            },
            animation: {
                'pulse-subtle': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
                'spin-slow': 'spin 8s linear infinite',
            },
        },
    },
    plugins: [],
};
