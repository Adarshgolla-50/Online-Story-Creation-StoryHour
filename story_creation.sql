create database story_creation_db;
use story_creation_db;
describe users;
CREATE TABLE users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL,
    email VARCHAR(100) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL,
    profile_pic VARCHAR(255),
    gender ENUM('Male', 'Female', 'Other') NOT NULL,
    genre VARCHAR(50),
    experience_level ENUM('Beginner', 'Intermediate', 'Advanced', 'Professional') DEFAULT 'Beginner',
    country VARCHAR(50),
    state VARCHAR(50),
    city VARCHAR(50),
    dob DATE,
    bio TEXT,
    role ENUM('user','author') DEFAULT 'user',
    is_first_login BOOLEAN DEFAULT TRUE,
	reset_token VARCHAR(255) DEFAULT NULL,
    reset_expiry DATETIME DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP    
);

-- ALTER TABLE users
-- ADD COLUMN role ENUM('user','author') DEFAULT 'user' AFTER bio;


drop table users;
-- ALTER TABLE users 
-- ADD COLUMN reset_token VARCHAR(255) DEFAULT NULL,
-- ADD COLUMN reset_expiry DATETIME DEFAULT NULL;

-- Alter table users
-- add column country VARCHAR(50),
-- add column state VARCHAR(50),
-- add column  city VARCHAR(50);

-- ALTER TABLE users
-- ADD COLUMN experience_level ENUM('Beginner', 'Intermediate', 'Advanced', 'Professional') DEFAULT 'Beginner' after genre;


desc users;
select * from users;



create table stories(story_id int primary key auto_increment,
					user_id int not null,
					title varchar(255) not null,                    
                    author varchar(100) not null,
                    genre varchar(50) not null,
                    filename varchar(50) not null,
                    story text not null, 
                    likes INT DEFAULT 0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
					constraint fk_user foreign key (user_id) references users(user_id) on delete cascade
                    );
                    


-- drop table stories;
desc story_likes;
desc stories;



-- ALTER TABLE stories ADD COLUMN likes INT DEFAULT 0;


select * from stories;


CREATE TABLE story_likes (
    like_id INT AUTO_INCREMENT PRIMARY KEY,
    story_id INT NOT NULL,
    user_id INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY unique_like (story_id, user_id),
    FOREIGN KEY (story_id) REFERENCES stories(story_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);
select * from story_likes;
-- drop table story_likes;




