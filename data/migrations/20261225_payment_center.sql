BEGIN;

CREATE TABLE pay_order (
	number VARCHAR(34) NOT NULL,
	token VARCHAR(48) NOT NULL,
	creator UUID NOT NULL,
	project UUID,
	target JSON NOT NULL,
	stage VARCHAR(16) NOT NULL,
	cents BIGINT NOT NULL,
	state VARCHAR(16) NOT NULL,
	created TIMESTAMP WITH TIME ZONE NOT NULL,
	expires TIMESTAMP WITH TIME ZONE NOT NULL,
	channel VARCHAR(24),
	merchant VARCHAR(100),
	serial VARCHAR(128),
	paid TIMESTAMP WITH TIME ZONE,
	fee BIGINT,
	settlement VARCHAR(128),
	refund VARCHAR(34),
	PRIMARY KEY (number),
	UNIQUE (token)
);

CREATE INDEX ix_pay_order_project ON pay_order (project);

CREATE INDEX ix_pay_order_state ON pay_order (state);

CREATE TABLE pay_event (
	id UUID NOT NULL,
	number VARCHAR(34) NOT NULL,
	kind VARCHAR(32) NOT NULL,
	channel VARCHAR(24),
	merchant VARCHAR(100),
	serial VARCHAR(128),
	actor UUID,
	cents BIGINT,
	note VARCHAR(256),
	created TIMESTAMP WITH TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (channel, merchant, kind, serial),
	FOREIGN KEY(number) REFERENCES pay_order (number)
);

CREATE INDEX ix_pay_event_number ON pay_event (number);

COMMIT;
