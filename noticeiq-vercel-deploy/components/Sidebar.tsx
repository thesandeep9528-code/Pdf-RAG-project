import Image from 'next/image';
import type { FC } from 'react';

type Props = {
  messages: Array<{ role: 'user' | 'ai'; text: string }>;
};

const Sidebar: FC<Props> = ({ messages }) => {
  const titles = messages
    .filter((m) => m.role === 'user')
    .map((_, i) => `Chat ${i + 1}`);

  return (
    <aside className="w-64 bg-surface p-4 overflow-y-auto">
      <div className="flex items-center mb-4">
        <Image src="/logo.png" alt="logo" width={32} height={32} className="mr-2" />
        <h1 className="text-xl font-semibold">Edusarthi AI</h1>
      </div>
      <button className="w-full py-2 mb-4 bg-primary text-white rounded hover:bg-primary/80">
        + New chat
      </button>
      <h2 className="text-muted mb-2">Recent chats</h2>
      <ul>
        {titles.map((t, idx) => (
          <li key={idx} className="py-1 hover:text-primary cursor-pointer">
            {t}
          </li>
        ))}
      </ul>
      <div className="mt-6">
        <h2 className="text-muted mb-2">Suggested topics</h2>
        <div className="grid grid-cols-1 gap-2">
          {['Exam dates', 'Admission criteria', 'Scholarships', 'Campus events'].map((q) => (
            <button
              key={q}
              className="p-2 bg-surface rounded hover:bg-surface/80 text-sm text-muted"
            >
              {q}
            </button>
          ))}
        </div>
      </div>
    </aside>
  );
};

export default Sidebar;
