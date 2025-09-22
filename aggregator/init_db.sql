CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assessments (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    question_id TEXT NOT NULL,
    score INTEGER NOT NULL,
    breakdown JSONB,
    feedback JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS learning_paths (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    plan JSONB NOT NULL,
    model TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE IF NOT EXISTS questions (
    id VARCHAR(10) PRIMARY KEY,
    type VARCHAR(20) NOT NULL CHECK (type IN ('writing', 'reading')),
    prompt TEXT NOT NULL,
    passage TEXT,
    level VARCHAR(20) NOT NULL CHECK (level IN ('beginner', 'intermediate', 'advanced')),
    model_answer TEXT NOT NULL,
    min_words INTEGER NOT NULL,
    max_words INTEGER NOT NULL,
    grammar_weight INTEGER NOT NULL,
    content_weight INTEGER NOT NULL,
    vocabulary_weight INTEGER NOT NULL,
    readability_weight INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO questions (id, type, prompt, passage, level, model_answer, min_words, max_words, grammar_weight, content_weight, vocabulary_weight, readability_weight) VALUES
('w1', 'writing', 'Describe your daily routine in detail, including at least one morning, afternoon, and evening activity.', NULL, 'beginner', 'I wake up at 7 am and brush my teeth. In the morning, I usually have breakfast and go to school. In the afternoon, I do my homework and sometimes play outside. In the evening, I have dinner with my family and watch TV before bed.', 60, 150, 30, 40, 20, 10),
('r1', 'reading', 'In your own words, explain who Marie Curie was and why she is important.', 'Marie Curie was a scientist who discovered two new elements, polonium and radium. She was the first woman to win a Nobel Prize, and the only person to win in two different sciences: physics and chemistry. Her research on radioactivity paved the way for many scientific advances.', 'intermediate', 'Marie Curie was a famous scientist who discovered polonium and radium. She won Nobel Prizes in both physics and chemistry for her work on radioactivity, which greatly advanced science.', 50, 120, 20, 50, 20, 10),
('w2', 'writing', 'Discuss both the advantages and disadvantages of social media in modern life.', NULL, 'advanced', 'Social media connects people globally, allows instant sharing of information, and can promote businesses. However, it can also spread misinformation, cause privacy issues, and contribute to addiction or mental health problems. Balancing its use is important.', 120, 250, 25, 45, 20, 10),
('w3', 'writing', 'Write a short paragraph about your favorite food and explain why you like it.', NULL, 'beginner', 'My favorite food is pizza. I like it because it has cheese, tomato, and many toppings. I often eat pizza with my family on weekends, and it makes me happy.', 40, 100, 30, 40, 20, 10),
('r2', 'reading', 'Summarize the achievement of the Wright brothers in your own words.', 'The Wright brothers, Orville and Wilbur, are famous for inventing the first successful airplane. In 1903, they made their first flight in North Carolina. Their invention changed the way people travel around the world.', 'beginner', 'The Wright brothers built the first airplane and flew it in 1903, which changed transportation forever.', 40, 90, 25, 45, 20, 10),
('w4', 'writing', 'Some people prefer to live in cities, while others like the countryside. Write about the advantages of each and explain which you prefer.', NULL, 'intermediate', 'Cities offer more jobs, entertainment, and services. Countryside life is peaceful, with fresh air and nature. I prefer the countryside because it is less stressful and healthier.', 80, 180, 25, 45, 20, 10),
('r3', 'reading', 'What caused the Great Fire of London and what were its effects?', 'The Great Fire of London happened in 1666. It started in a bakery and spread quickly because the houses were made of wood. The fire destroyed many buildings, but only a few people died.', 'intermediate', 'The fire started in a bakery and spread because the houses were wooden. It destroyed many buildings but caused few deaths.', 50, 120, 20, 50, 20, 10),
('w5', 'writing', 'Do you agree or disagree with the statement: ''Technology has made life better.'' Give reasons for your opinion.', NULL, 'intermediate', 'I agree that technology has made life better because it helps people communicate, travel, and work more easily. However, it can also cause problems like less face-to-face communication.', 100, 200, 25, 45, 20, 10),
('r4', 'reading', 'Why is climbing Mount Everest dangerous?', 'Mount Everest is the highest mountain in the world. Many climbers try to reach the top each year. The climb is very dangerous because of the cold, wind, and lack of oxygen.', 'beginner', 'It is dangerous because it is very cold, windy, and has little oxygen.', 30, 80, 20, 50, 20, 10),
('w6', 'writing', 'Write about a time when you overcame a challenge. What happened, and what did you learn?', NULL, 'advanced', 'When I moved to a new city, I felt lonely and anxious. I joined a sports club and made new friends, which helped me adapt. I learned that being open and persistent helps overcome difficulties.', 120, 250, 25, 45, 20, 10),
('r5', 'reading', 'What are two uses of the Internet mentioned in the text, and one concern?', 'The Internet has become an important part of daily life. People use it for communication, shopping, learning, and entertainment. While it is very useful, some people worry about online safety and privacy.', 'intermediate', 'The Internet is used for communication and shopping, but people worry about safety and privacy.', 40, 90, 20, 50, 20, 10),
('w7', 'writing', 'Some people believe space exploration is a waste of money, while others think it is important. Write an essay discussing both views and give your opinion.', NULL, 'advanced', 'Space exploration helps science and technology progress, and inspires new generations. However, it is very expensive, and some argue money should go to solving problems on Earth. I believe space exploration is important, but it should not take priority over urgent needs on Earth.', 150, 300, 25, 45, 20, 10),
('r6', 'reading', 'What did Rosa Parks do, and why was it important?', 'Rosa Parks is remembered as a key figure in the American civil rights movement. In 1955, she refused to give up her seat on a bus to a white passenger. Her action led to the Montgomery Bus Boycott, which became an important event in the fight against racial segregation.', 'intermediate', 'She refused to give up her seat on a bus in 1955. This started the Montgomery Bus Boycott, an important step in ending racial segregation.', 50, 120, 20, 50, 20, 10);



INSERT INTO users (username, password) VALUES
('student1', 'pass123'),
('student2', 'pass456')
ON CONFLICT DO NOTHING;
 