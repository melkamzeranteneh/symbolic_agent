; Keyword-to-category rules. Input facts carry (stv 1.0 0.9).
!(=> (keyword $case refund) (category $case billing) (stv 0.8 0.7))
!(=> (keyword $case charge) (category $case billing) (stv 0.8 0.7))
!(=> (keyword $case charged) (category $case billing) (stv 0.9 0.8))
!(=> (keyword $case invoice) (category $case billing) (stv 0.8 0.7))
!(=> (keyword $case payment) (category $case billing) (stv 0.8 0.7))
!(=> (keyword $case pay) (category $case billing) (stv 0.8 0.7))
!(=> (keyword $case bill) (category $case billing) (stv 0.8 0.7))
!(=> (keyword $case subscription) (category $case billing) (stv 0.8 0.7))

!(=> (keyword $case app) (category $case technical) (stv 0.8 0.7))
!(=> (keyword $case crash) (category $case technical) (stv 0.9 0.8))
!(=> (keyword $case error) (category $case technical) (stv 0.9 0.8))
!(=> (keyword $case bug) (category $case technical) (stv 0.9 0.8))
!(=> (keyword $case login) (category $case technical) (stv 0.9 0.8))
!(=> (keyword $case log_in) (category $case technical) (stv 0.9 0.8))
!(=> (keyword $case password) (category $case technical) (stv 0.8 0.7))
!(=> (keyword $case not_working) (category $case technical) (stv 0.8 0.7))

!(=> (keyword $case shipping) (category $case shipping) (stv 0.8 0.7))
!(=> (keyword $case shipment) (category $case shipping) (stv 0.9 0.8))
!(=> (keyword $case delivery) (category $case shipping) (stv 0.8 0.7))
!(=> (keyword $case tracking) (category $case shipping) (stv 0.9 0.8))
!(=> (keyword $case package) (category $case shipping) (stv 0.8 0.7))
!(=> (keyword $case order) (category $case shipping) (stv 0.8 0.7))

!(=> (keyword $case unacceptable) (category $case complaint) (stv 0.9 0.8))
!(=> (keyword $case worst) (category $case complaint) (stv 0.9 0.8))
!(=> (keyword $case terrible) (category $case complaint) (stv 0.9 0.8))
!(=> (keyword $case complaint) (category $case complaint) (stv 0.9 0.8))
!(=> (keyword $case angry) (category $case complaint) (stv 0.8 0.7))

!(=> (keyword $case opening_hours) (category $case general) (stv 0.8 0.7))
!(=> (keyword $case hours) (category $case general) (stv 0.8 0.7))
!(=> (keyword $case contact) (category $case general) (stv 0.8 0.7))
!(=> (keyword $case where) (category $case general) (stv 0.8 0.7))
!(=> (keyword $case when) (category $case general) (stv 0.8 0.7))

; Base forms are normalized by the Python tokenizer before facts are added.
!(=> (keyword $case freeze) (category $case technical) (stv 0.75 0.7))
!(=> (keyword $case load) (category $case technical) (stv 0.8 0.7))

; A second rule level demonstrates backward chaining from a queue goal.
!(=> (category $case billing) (queue $case finance) (stv 0.95 0.9))
!(=> (category $case technical) (queue $case technical_support) (stv 0.95 0.9))
!(=> (category $case shipping) (queue $case logistics) (stv 0.95 0.9))
!(=> (category $case complaint) (queue $case customer_relations) (stv 0.95 0.9))
!(=> (category $case general) (queue $case general_support) (stv 0.95 0.9))